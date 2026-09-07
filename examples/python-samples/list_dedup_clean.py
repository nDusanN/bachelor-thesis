def dedup_preserve_order(items):
    seen = set()
    result = []
    for x in items:
        if x not in seen:
            seen.add(x)
            result.append(x)
    return result


if __name__ == "__main__":
    print(dedup_preserve_order([1, 2, 2, 3, 1, 4]))
