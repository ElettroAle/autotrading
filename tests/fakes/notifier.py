from autotrading.domain.notifications.notification import Notification


class FakeNotifierAdapter:
    """The notifications handed to the channels of the tenant, in the order they came; a delivery never fails here."""

    def __init__(self) -> None:
        self.notifications: list[Notification] = []

    def execute(self, notification: Notification) -> None:
        self.notifications.append(notification)
