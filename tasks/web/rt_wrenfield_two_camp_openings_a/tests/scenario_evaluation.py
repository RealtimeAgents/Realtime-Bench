from importlib import import_module


def evaluate(world, env):
    return import_module(".real_tasks", env.__package__).evaluate(world, env)


def terminal_reason(world, env):
    return import_module(".real_tasks", env.__package__).terminal_reason(world, env)
