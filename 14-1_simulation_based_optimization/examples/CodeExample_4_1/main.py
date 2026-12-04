import simulation
import math
import itertools
import numpy as np
from tqdm import tqdm
from matplotlib import pyplot as plt

# Configurations
enable_print = False
grid_x_size = 5
grid_y_size = 5
num_stages = 6
stage_process_times = [10, 40, 200, 20, 200, 150]
stage_move_speeds = [10, 1, 20, 10, 4, 5]
stage_time_reduction_ratios = [2, 50, 7, 2, 25, 5]

# Create All Position Indices
grid_space_indices = range(grid_x_size*grid_y_size)
pos_combinations = itertools.combinations(grid_space_indices, num_stages)


# Source

if __name__ == '__main__':
    result_total_times = []
    result_pos_combinations = []

    for position_idices in tqdm(pos_combinations, desc='Progress', total=math.comb(grid_x_size*grid_y_size, num_stages)):
        total_time, positions = simulation.run.run(
            grid_x_size=grid_x_size,
            grid_y_size=grid_y_size,
            num_stages=num_stages,
            stage_process_times=stage_process_times,
            stage_move_speeds=stage_move_speeds,
            stage_time_reduction_ratios=stage_time_reduction_ratios,
            position_idices=position_idices,
            enable_print=enable_print
        )

        result_total_times.append(total_time)
        result_pos_combinations.append(positions)


# Analysis
    pos_index = range(len(result_total_times))
    took_total_time = result_total_times
    pos_content = result_pos_combinations

    min_idx = np.argmin(took_total_time)
    min_pos = result_pos_combinations[min_idx]

    print(f'min_idx: {min_idx}')
    print(f'min_total_time: {took_total_time[min_idx]}')
    print(f'min_positions: {min_pos}')

    plt.figure(figsize=(20, 5))
    plt.plot(pos_index, took_total_time, linestyle='None', marker='o',
             markersize=2, markerfacecolor='black', alpha=0.5)
    plt.plot([min_idx], [took_total_time[min_idx]], linestyle='None', marker='o',
             markersize=4, markerfacecolor='red', alpha=1)
    plt.xlabel = 'pos_index'
    plt.ylabel = 'took_total_time'
    plt.grid(True)
    plt.show()
