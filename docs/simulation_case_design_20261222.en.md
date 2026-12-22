# Simulation case-design capabilities

## What can be created

Simulation supports three sources of training scenarios.

1. Packaged resource scenarios for fixed regression, courses, and formal comparisons.
2. Authored patient drafts that a researcher or instructor can fill in and save as synthetic drafts.
3. Staged synthetic generation through knowledge, plan, patient, package, and review stages. The workflow is resumable and reviewable. Its output does not enter a formal test set directly.

The course workspace can also turn a shared training theme into a batch of cases. Cases must be reviewed individually and pass the course-coverage gate before the course can be saved.

## Patient-dossier detail

The patient editor supports:

- identity, including name, age or age band, gender, occupation, and relationship status
- a public presenting concern
- life background
- recent pre-session experiences with timing, event, impact, and disclosure level
- withheld concerns with disclosure level
- current emotions, patient goals, and training objectives
- communication style and disclosure preferences or resistance
- facilitating and blocking disclosure conditions for each background item, experience, and withheld concern

Disclosure conditions are short teaching controls such as “validate the emotion first, then ask about the concrete impact.” They are compiled into the private disclosure graph and interpreted by the existing disclosure controller. The learner-facing view does not expose hidden facts, their causes, or their conditions.

## Scenario-level controls

Single-scenario generation also supports:

- training family
- difficulty and risk bands
- training tags
- a recommended turn budget from 2 to 12
- scenario constraints up to 2,000 characters
- whether construction knowledge should be retrieved

Scenario constraints are sent through the staged generation input and persisted as `generation_constraints`. They constrain synthetic design, for example keeping an outpatient setting or prohibiting diagnoses, medication, and acute-crisis additions. They are design metadata, not runtime safety rules, and do not replace the risk bypass or disclosure controller.

## Defaults and governance

Leaving the new detail fields empty preserves the previous behavior. Generation uses the asynchronous job API with stage polling, refresh recovery, and retry from the unfinished stage. Generated scenarios remain `draft` and require structural checks, model review, and human approval before reuse.

The design keeps only high-value author controls in the form. More complex behavior should be tested through model review, runtime audits, and session traces instead of adding a growing list of state-rule fields.
