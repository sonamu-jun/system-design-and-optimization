import numpy as np
try:
    from . import model
except:
    import model


def run(grid_x_size, grid_y_size, num_stages,
        stage_process_times, stage_move_speeds, stage_time_reduction_ratios,
        position_idices, enable_print):

    # Create environment
    sim_model = model.LineSimulation(
        grid_x_size=grid_x_size,
        grid_y_size=grid_y_size,
        num_stages=num_stages
    )

    # Set positions of stages
    positions = [sim_model.grid_positions[position_idices[0]],
                 sim_model.grid_positions[position_idices[1]],
                 sim_model.grid_positions[position_idices[2]],
                 sim_model.grid_positions[position_idices[3]],
                 sim_model.grid_positions[position_idices[4]],
                 sim_model.grid_positions[position_idices[5]]]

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
                enable_print = enable_print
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
        print(f'-> Set position was: {positions}')
        print(f'-> Total time taken: {Total_time:.2f} (time units)')
    return Total_time, positions


if __name__ == '__main__':
    Total_time = run(
        grid_x_size=20,
        grid_y_size=10,
        num_stages=6,
        stage_process_times=[10, 20, 50, 5, 100, 75],
        stage_move_speeds=[0.35, 0.7, 0.5, 0.1, 1.8, 0.2],
        stage_time_reduction_ratios=[0, 0.2, 0.5, 0.8, 0.5, 0.4],
        position_idices=[50, 10, 150, 100, 70, 180],
        enable_print = True,
    )
