# limit is ignored for short listings

`collect(fetch, size=100, limit=5)` gives me all 30 items when the listing has 30. With a listing of 500 items the same call gives 5, as documented.

Also `limit=0` still makes a request. I would expect an empty list and no request at all.
