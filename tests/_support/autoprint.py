from invoke.tasks import task
from invoke.collection import Collection


@task
def nope(c):
    return "You can't see this"


@task(autoprint=True)
def yup(c):
    return "It's alive!"


@task(autoprint=True)
def numbers(c, count=3):
    yield from range(count)


@task(autoprint=True)
def values(c):
    return [1, 2]


@task(pre=[yup])
def pre_check(c):
    pass


@task(post=[yup])
def post_check(c):
    pass


sub = Collection("sub", yup)
ns = Collection(nope, yup, numbers, values, pre_check, post_check, sub)
