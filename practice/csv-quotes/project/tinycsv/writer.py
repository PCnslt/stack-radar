"""Write comma-separated text."""


def format_line(fields, separator=","):
    """Join fields into one line, quoting those that need it."""
    done = []
    for field in fields:
        text = str(field)
        if separator in text or '"' in text:
            text = '"' + text.replace('"', '""') + '"'
        done.append(text)
    return separator.join(done)
