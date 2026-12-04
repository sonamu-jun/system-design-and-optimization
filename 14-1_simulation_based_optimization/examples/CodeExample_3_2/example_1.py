# Bank renege example

import random
import simpy

RANDOM_SEED = 42
NEW_CUSTOMERS = 5
INTERVAL_CUSTOMERS = 10.0
MIN_PATIENCE = 1
MAX_PATIENCE = 3


def source(env, number, interval, counter):
    for i in range(number):
        c = customer(env, f'Customer{i:02d}', counter, time_in_bank=12.0)
        env.process(c)
        t = random.expovariate(1.0/interval)
        yield env.timeout(t)


def customer(env, name, counter, time_in_bank):
    arrive = env.now
    print(f'{arrive:7.4f} {name}: Here I am')

    with counter.request() as req:
        patient = random.uniform(MIN_PATIENCE, MAX_PATIENCE)
        results = yield req | env.timeout(patient)

        wait = env.now - arrive

        if req in results:
            print(f'{env.now:7.4f} {name}: Waited {wait:6.3f}')
            tib = random.expovariate(1.0/time_in_bank)
            yield env.timeout(tib)
            print(f'{env.now:7.4f} {name}: Finished')

        else:
            print(f'{env.now:7.4f} {name}: RENEGED after {wait:6.3f}')


random.seed(RANDOM_SEED)
env = simpy.Environment()

counter = simpy.Resource(env, capacity=1)
env.process(source(env, NEW_CUSTOMERS, INTERVAL_CUSTOMERS, counter))
env.run()
