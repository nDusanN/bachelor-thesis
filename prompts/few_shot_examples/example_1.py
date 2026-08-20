def average(numbers):
    total = 0
    for n in numbers:
        total += n
    return total / len(numbers)


def main():
    print(average([]))


if __name__ == "__main__":
    main()
