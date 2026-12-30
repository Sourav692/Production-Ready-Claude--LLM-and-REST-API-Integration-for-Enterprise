---
name: resolvedesk-course
description: Create, continue, or revise a module of the Claude API Integration course built around ResolveDesk. Use when starting F1, handling NEXT, REDO, or DEEPER for this course, or producing a module's HTML, Markdown, and code ZIP.
---

# ResolveDesk course

Create one module per turn for a Python developer preparing for applied AI engineering interviews on a laptop without a GPU. Use plain English, define terms on first use, and explain how the code behaves in production.

## Read the project sources

Locate the project root by finding the files below. Paths are relative to the root, even when the skill is invoked from a subdirectory.

- Read [Master_Prompt.md](../../../Master_Prompt.md) for the full course requirements. Its final line sets F1 as the starting module for a new course.
- Read [Claude_API_Integration_Course_English.md](../../../Claude_API_Integration_Course_English.md) for the module order, scope, ResolveDesk milestones, and level checkpoints.
- Inspect the relevant starter files and tests in [Claude_API_Course_Code.zip](../../../Claude_API_Course_Code.zip) before writing. Extend the supplied code. Document any replacement and its reason.
- Read earlier module artifacts when present. Preserve ResolveDesk names, interfaces, and project state. Treat the syllabus and starter archive as inputs when identifying which modules have been delivered.

## Select one module

- For a new course, start with `F1`. If the user names a module, use that module and check its syllabus prerequisites.
- `NEXT` builds the next module in syllabus order after the last completed module. If none exists, start with `F1`. At the end of the syllabus, report that the course is complete.
- `REDO <what>` revises the current module. `DEEPER <topic>` expands that topic within the current module. Update affected artifacts together.
- Use the conversation and existing deliverables to identify the current module. If the target remains ambiguous, ask for the module ID.

## Build the module

Before writing, check current official documentation for every API, model, price, and limit the module uses. Link the sources near the claims they support. If a fact cannot be verified, report the gap. If the syllabus or starter code contains an error, correct it and report the change.

Follow the [master prompt](../../../Master_Prompt.md) for the full checklist. Include an overview with outcomes, prerequisites, time, and the ResolveDesk milestone. Open with an enterprise failure the module prevents. Write three to six short lessons, each with a first-principles explanation, one everyday analogy, a step-by-step worked example with input and output, production trade-offs, and two self-check questions with hidden answers.

Teach the hardest concept with an interactive diagram. Explain the complete runnable code block by block, including what breaks when choices change. Give a guided lab with starter files, macOS/Linux and Windows commands, and expected output at each step. Include at least two deliberate failures with symptoms and diagnosis. Add a challenge with three hidden hints and keep full lab and challenge solutions with tests separate from the tasks.

Show common mistakes with the wrong version, the cause, and the correction. Include eight interview questions (three basic, three intermediate, two scenario-based) with a 60-second answer, a likely follow-up, and an example weak answer for each. Add a ten-question quiz with explained answers, a one-page summary with key rules, a decision table and commands, and a ResolveDesk project step with a "Done when" checklist.

For the last module of each level, include the syllabus checkpoint answers, a project review checklist, a 45-minute mock interview with a scoring guide, and a recap of concepts learners can easily confuse.

## Package and verify

Use the module ID in all three filenames and follow any output layout established by earlier modules.

- `<module>.html` contains the full module in a self-contained, mobile-readable page with light and dark modes, a contents menu, copy buttons, hidden answers, an interactive diagram, and saved progress.
- `<module>.md` contains the same teaching material, replacing interactive diagrams with Mermaid diagrams or tables.
- `<module>_code.zip` contains `starter/`, `solution/`, `tests/`, and a `README.md` with setup and test commands.

Run the code and tests with mocks by default to avoid spending money. Use fake credentials and synthetic data in examples. Handle truncated output, refusals, timeouts, rate limits, and invalid JSON where relevant. Retry only safe requests. Resolve identity, tenant, and permissions in trusted application code.

Check that the learner can complete the lab using only this module and earlier modules. Open the HTML at phone and desktop widths and try every interactive feature. Check that the Markdown and ZIP agree with the HTML and that the ZIP can be unpacked and used as documented.

Link the three deliverables and state what the learner will learn in three lines. Report mock test results, real-service checks that were not run, other verification gaps, and any syllabus or starter-code corrections. Stop after this module and wait for the next request.
