from celery import shared_task


@shared_task
def ping(message: str = "ping") -> str:
    """Sample task: proves the web app, the broker and a worker are wired together."""
    return f"pong: {message}"
