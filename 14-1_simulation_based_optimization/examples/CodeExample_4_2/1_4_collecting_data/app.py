import mesa
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

num_of_agents = 20
frame_interval = 0.5e-0
width = 10
height = 10


class MyAgent(mesa.discrete_space.CellAgent):
    def __init__(self, model, cell):
        super().__init__(model)
        self.cell = cell
        self.item = 5

    def move(self):
        self.cell = self.cell.neighborhood.select_random_cell()


class MyModel(mesa.Model):
    def __init__(self, num_of_agents, width, height, seed=None):
        super().__init__(seed=seed)
        self.num_agents = num_of_agents
        self.width = width
        self.height = height

        self.grid = mesa.discrete_space.OrthogonalVonNeumannGrid(
            (width, height), torus=False, capacity=10, random=self.random
        )

        MyAgent.create_agents(
            self, self.num_agents, self.random.choices(
                self.grid.all_cells.cells, k=self.num_agents)
        )

        self.datacollector = mesa.datacollection.DataCollector(
            model_reporters={
                "max_items": lambda m: max(a.item for a in m.agents)
            }
        )

    def _interact_in_cell_one(self, cell):
        agents_here = list(cell.agents)
        if len(agents_here) < 2:
            return

        donors = [a for a in agents_here if a.item > 0]
        if not donors:
            return
        donor = self.random.choice(donors)

        recipients = [a for a in agents_here if a is not donor]
        if not recipients:
            return
        recipient = self.random.choice(recipients)

        donor.item -= 1
        recipient.item += 1

    def make_interactions(self):
        self.agents.shuffle_do(method="move")

        for cell in self.grid.all_cells:
            self._interact_in_cell_one(cell)

        self.datacollector.collect(self)


class Visualizer:
    def __init__(self, model):
        self.model = model
        self.fig, (self.ax_map, self.ax_num_data) = plt.subplots(
            1, 2, figsize=(12, 6))

        self.line_x = []
        self.line_y = []

    def update_model(self, model):
        self.model = model

    def draw_map(self, i):
        self.ax_map.clear()

        agent_count_map = np.zeros(shape=(self.model.width, self.model.height))
        for cell in self.model.grid.all_cells:
            agent_count_map[cell.coordinate] = len(cell.agents)

        sns.heatmap(agent_count_map, cmap='rainbow', vmin=0, vmax=10,
                    annot=True, cbar=False, square=True, ax=self.ax_map)

        self.ax_map.set_title(f'Number of agents at each cell (iter: {i})')

    def draw_data(self, i):
        self.ax_num_data.clear()

        df = self.model.datacollector.get_model_vars_dataframe()
        y = np.max(df["max_items"].to_list())
        x = i
        print(df["max_items"].to_list())

        self.line_x.append(x)
        self.line_y.append(y)

        self.ax_num_data.plot(self.line_x, self.line_y,
                              marker='o', linestyle='-')

    def plot(self, frame_interval):
        plt.draw()
        plt.pause(frame_interval)


if __name__ == '__main__':
    model = MyModel(num_of_agents=num_of_agents,
                    width=width, height=height, seed=50)

    plt.ion()
    vis = Visualizer(model=model)
    for i in range(1000):
        model.make_interactions()
        vis.update_model(model=model)
        vis.draw_map(i)
        vis.draw_data(i)
        vis.plot(frame_interval=frame_interval)

    plt.ioff()
    plt.show()
