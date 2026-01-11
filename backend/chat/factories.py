import factory
from django.contrib.auth import get_user_model
from chat.models import ChatRoom, Message, ChatParticipant

User = get_user_model()


class ChatRoomFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatRoom

    name = factory.Sequence(lambda n: f"Chat Room {n}")
    created_by = factory.LazyFunction(
        lambda: User.objects.filter(is_active=True).first()
        or User.objects.create_user(
            username=f"user_{id(object())}", email=f"user_{id(object())}@test.com"
        )
    )
    is_active = True


class MessageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Message

    room = factory.SubFactory(ChatRoomFactory)
    sender = factory.LazyFunction(
        lambda: User.objects.filter(is_active=True).first()
        or User.objects.create_user(
            username=f"user_{id(object())}", email=f"user_{id(object())}@test.com"
        )
    )
    content = "Test message"
    message_type = "text"
    is_deleted = False


class ChatParticipantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatParticipant

    room = factory.SubFactory(ChatRoomFactory)
    user = factory.LazyFunction(
        lambda: User.objects.filter(is_active=True).last()
        or User.objects.create_user(
            username=f"user_{id(object())}", email=f"user_{id(object())}@test.com"
        )
    )
    is_muted = False
