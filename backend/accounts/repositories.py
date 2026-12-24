"""
Data access for users. See core/repository.py.

Scoping follows the top-down provisioning model: a super admin sees every
user, an agronomist only the farmers they manage, a farmer nobody.
"""

from django.contrib.auth import get_user_model

from core.repository import Repository

from .models import Role


class UserRepository(Repository):
    model = get_user_model()

    def for_actor(self, actor, role=None):
        if actor.is_super_admin:
            qs = self.all()
            if role:
                qs = qs.filter(role=role)
            return qs
        if actor.is_agronomist:
            return self.all().filter(role=Role.FARMER, managed_by=actor)
        return self.model.objects.none()

    def create_user(self, *, password, **fields):
        user = self.model(**fields)
        user.set_password(password)
        return self.save(user)

    def deactivate(self, user):
        """Soft delete: keeps the user's lands and report history intact."""
        return self.update(user, is_active=False)


users = UserRepository()
