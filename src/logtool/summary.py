"""Summarize validated application log records by level, service, and exact message."""

def summarize_records(records):
    """Return level, service, and exact-message counts under named dictionary keys."""
    levels_data = {}
    services_data = {}
    messages_data = {}
    for _, record in records:
        level = record["level"]
        service = record["service"]
        message = record["message"]
        levels_data[level] = levels_data.get(level, 0) + 1
        services_data[service] = services_data.get(service, 0) + 1
        messages_data[message] = messages_data.get(message, 0) + 1
    return {"levels": levels_data, "services": services_data, "messages": messages_data}
