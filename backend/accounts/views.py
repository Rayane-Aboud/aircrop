from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import Role
from .permissions import IsAgronomistOrSuperAdmin
from .repositories import users
from .serializers import (
    RoleTokenObtainPairSerializer,
    UserCreateSerializer,
    UserSerializer,
)

class LoginView(TokenObtainPairView):
    serializer_class = RoleTokenObtainPairSerializer


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    """
    Role-scoped user management (top-down provisioning):

      * super admin  -> sees all users; creates agronomists.
      * agronomist   -> sees only their own farmers; creates farmers.
      * farmer       -> no access.
    """

    permission_classes = [IsAgronomistOrSuperAdmin]

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        return UserSerializer

    def get_queryset(self):
        return users.for_actor(self.request.user, role=self.request.query_params.get('role'))

    def perform_create(self, serializer):
        actor = self.request.user
        target_role = serializer.validated_data.get('role')

        if actor.is_super_admin:
            # Super admin provisions agronomists (default) or other admins.
            if target_role == Role.FARMER:
                raise ValidationError(
                    'Super admin creates agronomists; farmers are created by their agronomist.'
                )
            data = dict(serializer.validated_data)
        elif actor.is_agronomist:
            # Agronomist may only create farmers, always owned by them.
            if target_role and target_role != Role.FARMER:
                raise PermissionDenied('Agronomists may only create farmer accounts.')
            data = {**serializer.validated_data, 'role': Role.FARMER, 'managed_by': actor}
        else:
            raise PermissionDenied('Not allowed to create users.')
        serializer.instance = users.create_user(**data)

    def perform_update(self, serializer):
        actor = self.request.user
        if actor.is_agronomist and serializer.instance.managed_by_id != actor.id:
            raise PermissionDenied('You can only edit your own farmers.')
        serializer.instance = users.update(serializer.instance, **serializer.validated_data)

    def perform_destroy(self, instance):
        actor = self.request.user
        if actor.is_agronomist and instance.managed_by_id != actor.id:
            raise PermissionDenied('You can only remove your own farmers.')
        # Soft-deactivate rather than hard delete to preserve report history.
        users.deactivate(instance)
