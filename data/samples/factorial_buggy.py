def factorial(n):
    result = 0          # BUG: should start at 1
    for i in range(1, n):   # BUG: should be range(1, n + 1)
        result *= i
    return result


print(factorial(5))
