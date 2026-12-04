import BPTK_Py
import ipywidgets as widgets
from IPython.display import display


model = BPTK_Py.Model(starttime=1.0, stoptime=10.0, dt=0.1, name="Population")


# 1) Stock
population = model.stock("population")
population.initial_value = 80_000_000.0

# 2) Flows
births = model.flow("births")
deaths = model.flow("deaths")

# 3) Converters / Constants
birthRate = model.converter("birthRate")
deathRate = model.converter("deathRate")
foodPerCap = model.converter("foodAvailablePerPerson")

# -- Extra constrans controlled by dashboard sliders
foodTotal = model.constant("foodAvailable")
birthRateScale = model.constant("birthRateScale")
deathRateScale = model.constant("deathRateScale")

# -- Default Values
foodTotal.equation = 80_000_000.0
birthRateScale.equation = 0.01
deathRateScale.equation = 1.0

# 4) Equations
# -- Food per capita = Total food / Population
foodPerCap.equation = foodTotal / population

# -- Birth rate increases with food per capita
birthRate.equation = birthRateScale * foodPerCap

# -- Death rate decreases with food per capita
model.points["deathRate"] = [
    (0.2, 0.05),
    (0.5, 0.03),
    (1.0, 0.02),
    (1.5, 0.015),
    (2.0, 0.012),
]
deathRate.equation = deathRateScale * \
    BPTK_Py.sd_functions.lookup(foodPerCap, "deathRate")

# -- Flows are rate x population
births.equation = birthRate * population
deaths.equation = deathRate * population

# -- Stock derivative = Inflows - Outflows (Euler integration over dt)
population.equation = births - deaths

# 5) Scenario registration
b = BPTK_Py.bptk()
# creates default 'base' scenario
b.register_model(model, scenario_manager="smPopulation")

# Optional comparison scenario: drastic food reduction
b.register_scenarios(
    scenario_manager="smPopulation",
    scenarios={
        "lowFood": {
            "equations": {
                "foodAvailable": 700_000.0
            }
        }
    }
)

# -----------------------------
# 6) Dashboard: widgets & plots
# -----------------------------
# Create dashboard bound to the "base" scenario
dashboard = BPTK_Py.visualizations.SimpleDashboard(
    b, scenario_manager="smPopulation", scenario="base")

# --- Widgets (tune ranges/steps as needed) ---
wdg_food = widgets.FloatSlider(
    description="Food total",
    min=100_000.0,
    max=200_000_000.0,
    step=100_000.0,
    value=80_000_000.0,
    readout_format=".0f",
)

wdg_birth_scale = widgets.FloatSlider(
    description="BirthRate scale",
    min=0.0,
    max=0.05,      # 0~5%/year
    step=0.0005,
    value=0.01,
    readout_format=".4f",
)

wdg_death_scale = widgets.FloatSlider(
    description="DeathRate scale",
    min=0.2,       # avoid too-close-to-zero extremes
    max=2.0,
    step=0.01,
    value=1.0,
    readout_format=".2f",
)

# --- Bind widgets to model constants ---
dashboard.add_widget(wdg_food, "foodAvailable")
dashboard.add_widget(wdg_birth_scale, "birthRateScale")
dashboard.add_widget(wdg_death_scale, "deathRateScale")

# --- Plots ---
# Tab 1: Stock (Population)
plot_population = dashboard.add_plot(
    equations=["population"],
    names=["Population"],
    title="Population Over Time",
    x_label="Time (years)",
    y_label="People",
)

# Tab 2: Flows (Births vs Deaths)
plot_flows = dashboard.add_plot(
    equations=["births", "deaths"],
    names=["Births", "Deaths"],
    title="Flows: Births vs Deaths",
    x_label="Time (years)",
    y_label="People / year",
)

# Tabs container
tabs = widgets.Tab(children=[plot_population, plot_flows])
tabs.set_title(0, "Population")
tabs.set_title(1, "Flows")

# Controls container (sliders)
controls = widgets.VBox([wdg_food, wdg_birth_scale, wdg_death_scale])

# Display in notebook and start the interactive dashboard
display(tabs)
display(controls)
dashboard.start()
