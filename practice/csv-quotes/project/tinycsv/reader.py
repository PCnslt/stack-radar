"""Read comma-separated text."""


def parse_line(line, separator=","):
    """Split one line into fields. Fields may be wrapped in double quotes."""
    fields = []
    field = ""
    quoted = False
    for character in line:
        if character == '"':
            quoted = not quoted
        elif character == separator and not quoted:
            fields.append(field)
            field = ""
        else:
            field += character
    fields.append(field)
    return fields


def read(text, separator=","):
    """Return a list of dictionaries, using the first line as the keys."""
    lines = [line for line in text.splitlines() if line]
    header = parse_line(lines[0], separator)
    return [dict(zip(header, parse_line(line, separator))) for line in lines[1:]]
