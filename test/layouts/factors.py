"""Check each physical choice in small examples without requiring a Cartesian product."""


def assert_factors(test, rows, *choices):
    columns = zip(*rows, strict=True)
    for i, (values, expected) in enumerate(zip(columns, choices, strict=True)):
        with test.subTest(factor=i):
            test.assertEqual(set(values), set(expected))
