import mesa
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

num_of_agents = 5
frame_interval = 0.5e-0
width = 10
height = 10


class MyAgent(mesa.discrete_space.CellAgent):  # <--- Modified
    def __init__(self, model, cell):
        super().__init__(model)
        self.cell = cell  # <--- Added

    def move(self):  # <--- Added
        self.cell = self.cell.neighborhood.select_random_cell()


class MyModel(mesa.Model):
    def __init__(self, num_of_agents, width, height, seed=None):
        super().__init__(seed=seed)
        self.num_agents = num_of_agents
        self.width = width
        self.height = height

        self.grid = mesa.discrete_space.OrthogonalVonNeumannGrid(
            (width, height), torus=False, capacity=5, random=self.random
        )  # <--- Added

        MyAgent.create_agents(
            self, self.num_agents, self.random.choices(
                self.grid.all_cells.cells, k=self.num_agents)
        )

    def make_interactions(self):  # <--- Added
        self.agents.shuffle_do(method="move")


class Visualizer:
    def __init__(self):
        self.fig, self.ax = plt.subplots(figsize=(7, 7))

    def plot(self, model, i):
        self.ax.clear()

        agent_count_map = np.zeros(shape=(model.width, model.height))
        for cell in model.grid.all_cells:
            agent_count_map[cell.coordinate] = len(cell.agents)

        self.ax = sns.heatmap(agent_count_map, cmap='rainbow', vmin=0, vmax=10,
                              annot=True, cbar=False, square=True)

        self.ax.set_title(f'Number of agents at each cell (iter: {i})')

        plt.draw()
        plt.pause(frame_interval)


if __name__ == '__main__':
    model = MyModel(num_of_agents=num_of_agents,
                    width=width, height=height, seed=50)

    plt.ion()
    vis = Visualizer()
    for i in range(1000):
        model.make_interactions()
        vis.plot(model, i)

    plt.ioff()
    plt.show()
