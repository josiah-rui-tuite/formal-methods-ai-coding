# 割引の計算を z3-solver で調べる（第6章の例）
from z3 import And, If, Ints, Not, Solver, sat

total, coupon = Ints("total coupon")
due = total - total / 10 - coupon
fixed = If(due < 0, 0, due)


def search(name, result):
    solver = Solver()
    solver.add(total >= 0, coupon >= 0)
    solver.add(Not(And(0 <= result, result <= total)))
    answer = solver.check()
    print(name, answer)
    if answer == sat:
        print(solver.model())


search("before", due)
search("fixed", fixed)
