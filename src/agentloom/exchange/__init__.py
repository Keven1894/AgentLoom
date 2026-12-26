"""Moving skills between an instance and the public framework: ``agentloom exchange``.

``push`` turns the instance's own skill, with its knowledge and rules, into files for a co-agenticOS domain pack.
``pull`` brings upstream changes into the instance. Both are workflows of ``agentloom_runtime.workflow``: code decides
the steps, one vendor's model works, another vendor's reviews, and a named person lets the result out. What was
accepted once is kept in ``.agentloom/exchange/``, so the next run pays only for what changed.

Guide: ``docs/guides/skill-exchange.md``.
"""
