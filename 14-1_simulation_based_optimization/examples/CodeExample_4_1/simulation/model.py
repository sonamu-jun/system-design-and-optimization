import simpy
import numpy as np


class LineSimulation:

    # Init method
    def __init__(self, grid_x_size, grid_y_size, num_stages):
        self.env = simpy.Environment()
        self.grid_positions = [(i, j) for i in range(grid_x_size)
                               for j in range(grid_y_size)]
        self.num_stages = num_stages
        self.resource = simpy.Resource(self.env, capacity=1)
        self.stage_total_times = []

    # Stage processes
    def run_stage(self, stage_idx, stage_position, distant_to_next, process_time, move_speed, time_reduction_ratio, enable_print):
        with self.resource.request() as req:
            if enable_print:
                print(
                    f'[Stage {stage_idx}] Waiting for process at position {stage_position}')
            yield req

            if enable_print:
                print('====================================================')
                print(f'[Stage {stage_idx}] Start processing')
            effective_time = max(
                10, process_time - (distant_to_next)*time_reduction_ratio)
            yield self.env.timeout(effective_time)
            if enable_print:
                print(
                    f'[Stage {stage_idx}] Processing finished (took {effective_time:.2f})')

            move_time = 0
            if distant_to_next > 0:
                if enable_print:
                    print(f'[Stage {stage_idx}] Moving to next stage')
                move_time = distant_to_next / move_speed
                yield self.env.timeout(move_time)
                if enable_print:
                    print(
                        f'[Stage {stage_idx}] Move finished (took {move_time:.2f})')

        # Record
        self.stage_total_times.append(effective_time + move_time)


if __name__ == '__main__':
    # Configuration
    enable_print = True

    # Create environment
    sim_model = LineSimulation(grid_x_size=20, grid_y_size=10, num_stages=6)

    # Set stage properties
    stage_process_times = [10, 20, 50, 5, 100, 75]  # time units
    stage_move_speeds = [0.35, 0.7, 0.5, 0.1,
                         1.8, 0.2]  # grid units per time unites
    stage_time_reduction_ratios = [0, 0.2, 0.5, 0.8, 0.5, 0.4]  # 0-1

    # Set positions of stages
    positions = [sim_model.grid_positions[90],
                 sim_model.grid_positions[10],
                 sim_model.grid_positions[150],
                 sim_model.grid_positions[100],
                 sim_model.grid_positions[70],
                 sim_model.grid_positions[180]]

    # Calculate Euclidean distances
    distances = []
    for i in range(sim_model.num_stages-1):
        cur_pos = np.array(positions[i])
        next_pos = np.array(positions[i+1])
        distances.append(np.linalg.norm(next_pos-cur_pos, ord=2))
    distances.append(0)

    # Register stages
    for i in range(sim_model.num_stages):
        sim_model.env.process(
            sim_model.run_stage(
                stage_idx=i,
                stage_position=positions[i],
                distant_to_next=distances[i],
                process_time=stage_process_times[i],
                move_speed=stage_move_speeds[i],
                time_reduction_ratio=stage_time_reduction_ratios[i],
                enable_print = enable_print,
            )
        )

    # Run
    if enable_print:
        print('\n====================================================')
    sim_model.env.run()

    # Report results
    if enable_print:
        print('====================================================')
    Total_time = np.sum(sim_model.stage_total_times)
    if enable_print:
        print(f'-> Total time taken: {Total_time:.2f} (time units)')
