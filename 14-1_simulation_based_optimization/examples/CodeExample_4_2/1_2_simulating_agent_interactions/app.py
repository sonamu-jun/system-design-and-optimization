import mesa
import numpy as np
import matplotlib.pyplot as plt

num_of_agent = 20
num_item_for_each_agent = 5
num_iter = 1000
frame_interval = 1e-3


class MyAgent(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)

        self.item = num_item_for_each_agent  # <--- Added

    def introduce_self(self):
        print(f"My ID is {self.unique_id}")

    def give_item(self):  # <--- Added
        if self.item > 0:
            other_agent = self.random.choice(seq=self.model.agents)
            if other_agent is not None:
                other_agent.item += 1
                self.item -= 1


class MyModel(mesa.Model):
    def __init__(self, num_of_agents, seed=None):
        super().__init__(seed=seed)
        self.num_agents = num_of_agents

        MyAgent.create_agents(model=self, n=num_of_agents)

    def check_agents(self):  # <--- Modified
        self.agents.do(method="introduce_self")

    def make_interactions(self):  # <--- Added
        self.agents.shuffle_do(method="give_item")


class Visualizer:
    def __init__(self, num_agents):
        self.fig, self.ax = plt.subplots(figsize=(20, 5))
        self.num_agents = num_agents

    def plot(self, model, i):
        self.ax.clear()

        items = [a.item for a in model.agents]
        self.ax.hist(items, num_of_agent * num_item_for_each_agent + 1,
                     align='mid', rwidth=0.8, color='skyblue', edgecolor='black')

        self.ax.set_title(f'Frequency of number of item per agent (iter: {i})')
        self.ax.set_xlabel('Number of item')
        self.ax.set_ylabel('Number of agents')
        self.ax.set_ylim(0, self.num_agents)
        self.ax.set_yticks(np.arange(0, self.num_agents))

        xmin, xmax = self.ax.get_xlim()
        self.ax.set_xticks(np.arange(0, xmax + 5, 5))

        plt.draw()
        plt.pause(frame_interval)


if __name__ == '__main__':
    model = MyModel(num_of_agents=num_of_agent, seed=20)
    model.check_agents()

    plt.ion()
    vis = Visualizer(num_agents=model.num_agents)
    for i in range(num_iter):
        model.make_interactions()
        vis.plot(model, i)

    plt.ioff()
    plt.show()
