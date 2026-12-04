import sys

num_of_elements = 100000


def normal_method():
    return [i for i in range(num_of_elements)]


def generator():
    for i in range(num_of_elements):
        yield i


n = normal_method()
g = generator()

for i in n:
    print(f"n_{n[i]}")
    print(f"g_{next(g)}")


print(f"Memory size of normal method: {sys.getsizeof(n)} bytes")
print(f"Memory size of for generator: {sys.getsizeof(g)} bytes")