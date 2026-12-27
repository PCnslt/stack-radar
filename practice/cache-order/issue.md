# Updating an existing key throws away another entry

With a full cache, setting a key that is already there removes a different key, even though no room is needed:

```python
cache = Cache(2)
cache.set("a", 1)
cache.set("b", 2)
cache.set("b", 3)
cache.get("a")   # None, expected 1
```

An updated key should also count as recently used, the same as after `get`.
