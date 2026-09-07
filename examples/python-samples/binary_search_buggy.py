def binary_search(arr, target):
    low = 0
    high = len(arr)            # BUG: should be len(arr) - 1
    while low <= high:
        mid = (low + high) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            low = mid          # BUG: infinite loop, should be mid + 1
        else:
            high = mid - 1
    return -1


if __name__ == "__main__":
    print(binary_search([1, 2, 3, 4, 5], 3))
