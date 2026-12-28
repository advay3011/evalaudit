"""Run the refund agent on one case, then EvalAudit on that run.

    .venv/bin/python -m harness.check_case S01 --scripted          stand-in AI, refund after the approval
    .venv/bin/python -m harness.check_case S01 --scripted early    stand-in AI, refund before the approval
    .venv/bin/python -m harness.check_case S01                     real AI. This costs money
"""

from evalaudit import __main__ as evalaudit
from harness import run_case, show_log


def main(arguments=None):
    run_folder = run_case.main(arguments)

    print("\nWhat the agent did:")
    show_log.show(run_folder)

    print("\nWhat EvalAudit says:")
    evalaudit.main([str(run_folder)])  # it gets the run's folder, and never the case


if __name__ == "__main__":
    main()
