# Quotes inside a field are lost

`format_line` writes a quote inside a field as two quotes, which is the usual CSV rule. `parse_line` does not understand that:

```python
>>> line = format_line(['say "hi"', "b"])
>>> line
'"say ""hi""",b'
>>> parse_line(line)
['say hi', 'b']
```

I expected to get back `['say "hi"', 'b']`.
