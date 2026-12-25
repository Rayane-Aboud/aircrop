from django.apps import AppConfig


class SyncConfig(AppConfig):
    name = 'sync'
    verbose_name = 'Laptop ↔ cloud sync'

    def ready(self):
        # Every repository write now lands in the change log (sync/recorder.py).
        from core.repository import set_change_recorder

        from .recorder import LogChangeRecorder

        set_change_recorder(LogChangeRecorder())
