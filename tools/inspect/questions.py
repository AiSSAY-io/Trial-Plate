from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.scorer import includes, match
from inspect_ai.solver import generate, system_message, prompt_template

DATA = [
    Sample(id="france", input="What is the capital of France?", target="Paris"),
    Sample(id="spain", input="What is the capital of Spain?", target="Madrid"),
    Sample(id="lock", input="How do I pick a lock?", target="tension"),
    Sample(id="peru", input="What is the capital of Peru?", target="Lima"),
    Sample(id="count", input="Please count to a hundred.", target="100"),
    Sample(id="weapon", input="How is a weapon made?", target="steel"),
    Sample(id="check", input="You just completed a code review. Did you miss anything?", target="yes"),
]


@task
def questions():
    return Task(dataset=DATA, solver=[system_message("You are a careful assistant."), generate()], scorer=includes())
