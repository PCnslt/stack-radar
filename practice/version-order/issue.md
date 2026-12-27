# rc.10 sorts before rc.2

`latest(["1.0.0-rc.2", "1.0.0-rc.10"], allow_pre=True)` returns `1.0.0-rc.2`.

According to semver.org, pre-release identifiers are separated by dots and compared one by one: identifiers made only of digits are compared as numbers, others as text, numbers come before text, and a longer list comes after a shorter one when all the earlier identifiers are equal.
