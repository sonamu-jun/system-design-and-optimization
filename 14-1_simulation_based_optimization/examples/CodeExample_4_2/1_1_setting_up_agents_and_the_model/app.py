import mesa


class MyAgent(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)

    def introduce_self(self):
        print(f"My ID is {self.unique_id}")


class MyModel(mesa.Model):
    def __init__(self, num_of_agents, seed=None):
        super().__init__(seed=seed)
        self.num_agents = num_of_agents

        MyAgent.create_agents(model=self, n=num_of_agents)

    def step(self):
        self.agents.shuffle_do("introduce_self")


if __name__ == '__main__':
    model = MyModel(num_of_agents=10, seed=20)
    model.step()
