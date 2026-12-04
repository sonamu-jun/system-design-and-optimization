import simpy


def car(env, name, bcs, driving_time, charge_duration):
    yield env.timeout(driving_time)

    print(f"{name} Arriving at {env.now}")
    with bcs.request() as req:
        yield req

        print(f"{name} Starting to charge at {env.now}")
        yield env.timeout(charge_duration)
        print(f"{name} leaving the bcs at {env.now}")


env = simpy.Environment()
bcs = simpy.Resource(env, capacity=2)

for i in range(4):
    env.process(car(env, f"Car_{i}", bcs, i*2, 5))

env.run()