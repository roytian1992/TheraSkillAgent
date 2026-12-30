# TheraSkillAgent illustrated user guide

[中文](user_guide.zh.md) · [First installation](resource_installation.en.md) · [Deployment and models](deployment.en.md) · [All guides](README.md)

For `0.6.0rc4.dev7`. This guide uses fictional material to walk through counseling practice, review against a transcript, course assignments and supervision knowledge.

## 1. Start at the workbench

Open the [local workbench](http://127.0.0.1:5176/). Choose a work area or use the top navigation to reach the assistant, task history or model settings. The language switch is at the top right.

![Assistant entry point and eight workspaces](images/user-guide/en/workbench.png)

| Goal | Starting point |
|---|---|
| Practice a single conversation | Simulation |
| Open an assigned exercise | Courses & progress → Learner |
| Examine a particular response | Transcript analysis or Expert studio → Response review |
| Prepare teaching material | Knowledge & indexes |
| Find a task that needs input | Tasks & history |

Before importing your own material, de-identify it and check that its intended use is permitted. If you configure a remote provider, material sent to that provider leaves your computer. For a first exercise, use the fictional scenario or built-in transcript.

## 2. Check your connections

Review **Getting ready** on the home page. Open **Models & connections** to configure the chat model and BGE-M3 separately. The screenshot shows example settings for a test environment.

![Separate chat and embedding settings](images/user-guide/en/provider.png)

1. Under **Chat model**, set the model, base URL and key if needed. Use **Test LLM**. A blank field keeps a key for the same service. When switching services, enter a new key or save a blank field to remove the previous key.
2. Under **Embedding model**, select **Test BGE-M3**. Check the time and dimensions. A custom endpoint overrides the default URL. See the [installation guide](resource_installation.en.md) for the revision.
3. **Test current values** calls both services. **Test then save** saves only after both checks succeed. **Save configuration** stores the values without testing.
4. Adjust the assistant request timeout separately for slow reasoning models. One task can involve several requests.

“Saved” confirms that the settings were loaded. Test the connection before generating text. To browse an active index by tag, go straight to **Knowledge & indexes**.

## 3. Ask for a response review

Choose **Review a therapist response** on the home page. Describe the exercise, label the speakers and specify how the feedback will be used.

![Fictional text in the assistant before submission](images/user-guide/en/assistant.png)

For example, ask which part of a concern the therapist acknowledged, which words support that interpretation, and how the therapist could check the client's experience without presuming it.

1. Choose **Use knowledge** or **Model only**. Press Enter to send or Shift + Enter for a new line.
2. Check the task name above the reply. Expand the retrieved candidates to inspect their passages.
3. Separate observations supported by the words from interpretations that need clarification. One expression of worry cannot establish a persistent trait.
4. Switching conversations keeps separate unsent drafts on the current page. Save any important edits before refreshing.

> If a retrieved passage concerns an appointment but the client described a school application, check the situations before using the passage. Inspect each candidate for relevance.

## 4. Practice a simulated session

Open **Simulation**, select **Learner** and choose Lin. If the library is empty, install the fictional case using the [installation guide](resource_installation.en.md) and return to Simulation.

![Choose the role, opening speaker and practice goals](images/user-guide/en/simulation.png)

1. Read the brief, goals and visible role card. The example suggests three exchanges, with room for the client to choose where to begin.
2. Choose to play the therapist or the client. When playing the therapist, select who speaks first. Click **Start training**.
3. Send one response at a time. You can draft your next line during a state update. Wait until sending becomes available.
4. Pause to take a break. Reopen the same session under **Training history** and resume. End the exercise when you are ready for review.

If a reply is visible but the state update failed, use the recovery control for that step. Sending your previous line again could duplicate the exchange.

## 5. Verify a review against the dialogue

Read the transcript before the model draft. The example has three replies from the simulated client and three from the learner. The progress counter shows three exchanges and source coverage counts six utterances.

![The fourth utterance in a separate review. The original Chinese wording is preserved](images/user-guide/en/review.png)

1. Choose **View turn 4** below a quote. Read the highlighted turn and the adjacent dialogue. Select **Back to review quote** to return.
2. Open **Transcript quotes** to check the context. Coverage counts the text processed. Compare **Model summary and hypotheses** with the exercise objective and verify the interpretations.
3. For “Not evaluable,” check that both speakers contributed and state updates finished. When generation fails, retry the review on the saved record.
4. Researchers can use **Start separate review** to create a separate record while preserving the original session and feedback. This view counts each speaker’s utterances.

The quote in this exercise describes a worry about the supervisor's opinion. A claim about enduring self-worth needs more evidence. A second model review still requires instructor judgment.

## 6. Import a case draft

Open the case workspace from an ended session. The session ID is filled in so you can trace the draft back to its source.

![An imported practice case with six original utterances](images/user-guide/en/case.png)

1. Check the session ID and give the case a recognizable title such as “Initial session · Application worries.”
2. Click **Import case draft**. The draft is created only after you submit the form.
3. Expand **View dialogue** on the case card. Check speaker labels, order and wording. Refresh to verify that the draft is still available.

The transcript stays in its original language. A case draft is available for review. Importing it leaves courses and the active knowledge index unchanged. Use the history link to return to the source.

## 7. Design or adapt a scenario

Switch to **Instructor** or **Researcher** in Simulation. Write the dossier yourself or describe a teaching goal to generate a draft. To preserve a working case, edit a copy.

![Editing a separate instructor draft](images/user-guide/en/scenario.png)

1. Describe the behavior the learner should practice, such as asking where the client wants to begin.
2. Enter the public concern, recent events, communication preferences and goals. Set disclosure conditions for information the client may reveal later.
3. Check the chronology and consistency of details, then save the draft.
4. Switch to the learner view to verify what the learner can see. Review a case before using it for teaching.

For a first attempt, choose one objective and one recent event. Keep information intended for discovery out of the opening description. See [scenario design](simulated_patients.en.md) for the full set of fields.

## 8. Prepare and export a transcript

Open **Transcript analysis**. Choose **Load fictional example** or read a de-identified file. Keep one speaker and utterance on each line.

![Checking four turns and preparing a transcript bundle](images/user-guide/en/transcript.png)

1. Select **Inspect** and click **Run**. Check the roles, such as **Client** and **Therapist**. To change a role, use the drop-down and run again.
2. **Analyze** produces a structured analysis. In **Multi-skill review**, choose **Review plan** to check the skills and scope before generation.
3. **Call model** submits the material for review. **Turns and source evidence** shows the original wording. If the wording changed, expand **View normalized text** to compare the two.
4. Select **Package bundle**, run it, and download the ZIP. Check whether the raw input was included.

Even when you exclude the original file, `turns.jsonl` in the ZIP contains the original utterances, roles and source line numbers. Check the full text before sharing.

## 9. Browse and search supervision knowledge

Open **Knowledge & indexes → Find knowledge**. Browse by metadata to prepare a lesson, or ask a question about a specific situation.

![An English alias locates a paired tag and a Chinese principle](images/user-guide/en/search.png)

1. Leave the question blank and enter `pressure to fit in` in the tag field. It resolves to “同伴压力 · peer pressure.”
2. Choose **Browse records**. Expand the match details and examine the title, passage, English description and tags for `T33`.
3. Clear filters. Try “The client is afraid of being excluded if they say no to their classmates.” This uses BGE-M3 and keyword search.
4. A question plus filters narrows the search. If relevance is insufficient, keep the filters and clear the question to browse that set.

Filtered browsing uses ID order with up to 20 items per page. Multiple retrieval routes to the same principle are grouped.

## 10. Trace a principle to a Skill step

Choose a topic or linked Skill, then select a specific step. Start with one filter and observe the results before adding another.

![Matching principles for a chosen Skill and step](images/user-guide/en/skill-links.png)

- Tags on a result can be used as new filters. Expand **Match details and linked steps** to examine a relationship.
- If there is no intersection, remove a step or topic and add criteria back one at a time.
- Before using a step, check the conversational goal, applicable limits and the client's willingness to try it.

A **Skill card** represents a situation, actions and steps for retrieval. A **task skill** is an installed capability the agent can call. Check its requirements under **Automated tasks**. The two counts describe different resources.

## 11. Edit knowledge and test an index

Open the matching knowledge detail. Read the passage, intended context and boundaries before expanding the source and index information.

![A principle with bilingual retrieval text and tags](images/user-guide/en/knowledge-detail.png)

1. Edit the title and text where allowed. Check whether the English description, tags, situations and steps still apply.
2. Rebuild the index, or select a source under **Add knowledge** and build a version with a new name. Follow the job as it runs.
3. Under **Manage versions**, verify the candidate and use **Try searching** to inspect several questions and tags.
4. Compare behavior and obtain human review before replacing the active index. Candidate testing leaves the active version in use.

Install the matching precomputed index for first use. Rebuild when you change the knowledge, embedding settings or retrieval version. See [knowledge and indexes](knowledge_and_indexes.en.md).

## 12. Inspect source samples for extraction

In **Knowledge extraction**, upload authorized material or enter a path the application server can read. Inspect the input before choosing the fields to retain.

![Two fictional records available for preview immediately after upload](images/user-guide/en/extraction.png)

1. Open **View source samples** and check the record count, wording and structure. Use **Change file** to replace the selection.
2. Define the goal, extraction unit and output fields. For example, request a response strategy and the exact words supporting it.
3. Asking the model to propose fields sends up to five samples. Review and confirm the plan, then run a small sample.
4. Compare the candidates with their sources. Accept the sample only after checking the supporting quotes. Check again after changing the source or fields.

The extracted candidates require review. Finishing the job leaves the active teaching knowledge unchanged.

## 13. Review and revise in Expert studio

Choose **Response review**, paste a fictional or de-identified exchange and click **Review response**. Return to the task through **Saved jobs** while it runs.

![Quote 3 identifies the question in a Chinese training exchange](images/user-guide/en/expert.png)

1. Read the draft, then expand the source observations. Choose **Quote 3** in the draft or a numbered reference in the review to locate the quoted words.
2. Open **Retrieved candidates** and check relevance. Remove unsupported interpretations from your revision.
3. Edit the expert revision and save. Reopen the task to inspect the draft and saved revisions.
4. Export Markdown for reading. JSON also includes the input and task record. Treat both files as containing dialogue material.

**Feedback review** shows work assigned to the current profile. **Knowledge contribution** submits material for review. **Content lab** develops explicitly synthetic teaching dialogues.

## 14. Design and assign a course

Open **Courses & progress** as **Instructor**. Choose **Design & assign**. Describe your teaching goal or open the advanced editor and start with a template.

![A course draft with teaching objectives and observable behaviors](images/user-guide/en/course.png)

1. Set the title, competency, stage and level of difficulty.
2. Write an observable behavior for each objective. For empathy, you might ask learners to reflect an explicitly expressed emotion and invite correction.
3. Check the knowledge cards and micro-practices. Select an approved case, save the course and assign it to a learner label.
4. Record that label so learners can open the assignment. Instructors can filter progress by the same label.

A separate practice label such as “Group A” works well for a first exercise. See the [course guide](learning.en.md) for more settings.

## 15. Open an assignment as a learner

Switch to **Learner** and enter the same label used for assignment. Click **Load progress**, find the course and read the next step.

![A learner’s assigned course and knowledge cards](images/user-guide/en/learner.png)

1. Identify the target behavior. Read the knowledge card and decide which client words would make a response appropriate.
2. Enter your response and reflection, then click **Submit micro-practice**. Use **Get practice feedback** for AI feedback. Instructor comments are saved separately.
3. If the review is **Incomplete**, use **Retry feedback**. Your response is saved. Use **Show feedback task ID** to identify the task.
4. Select **Dialogue evidence** or **Knowledge evidence** to see the highlighted passage. Use **Show source IDs** to check the source.
5. Open the full case or link an existing session. If the course is missing, check the workspace and learner label.

The course page records assignments, submissions and feedback. Assessing learning outcomes requires a corresponding educational evaluation.

## 16. Inspect skills and start a task

Open **Automated tasks** on the home page. To inspect available skills first, choose **Getting ready → Task skills** and follow the link to the registry.

![Runtime requirements and a document structure check on the selected skill card](images/user-guide/en/skills.png)

1. Read the name, purpose and dependencies on the skill card. Click **Structural check** to display its documentation suggestions.
2. Return to the task form and specify the expected output, evidence requirements and points where you want to confirm a decision.
3. Pick an installed skill or let the agent choose one. Check the input, start the task and review the plan and results.
4. Opening a saved task takes you to its progress or result. Check **Task result** and the number of tool calls. Expand **Task ID and execution records** to trace what happened.

Readiness reports configured dependencies. The structure score checks headings and formatting. Assess actual performance by inspecting outputs, citations and failures.

## 17. Resume interrupted work

Choose **Tasks & history** from the top navigation. Search by title or task ID and combine type and status filters.

![Search and status filters in task history](images/user-guide/en/tasks.png)

- **Active & attention** shows work in progress and items waiting for input or confirmation. Open the detail to check the current step.
- Reopen completed work in **History**. Archiving keeps the result. Select **Restore** in **Archived** to return a task to the list for its current status.
- **Training history** contains simulation transcripts. **Saved jobs** in Expert studio provides access to review versions and exports.
- After a connection interruption, check the job status first. If it failed, retry the original task and check which stages finished.

If history is missing after a restart, verify that `THERASKILL_AGENT_ROOT` points to the original workspace.

## 18. Check a candidate before release

**Pre-release checks** help maintainers compare the effect of changing a knowledge index or Skill on the same cases. This is separate from routine practice.

![Selecting the candidate, baseline and cases for a comparison](images/user-guide/en/evaluation.png)

1. Check the current version, cases and rubric. For an existing baseline, confirm its knowledge, model and task settings.
2. Select the candidate. Keep the cases and rubric constant. Check the scope, services and expected cost before starting.
3. Inspect output differences, especially evidence errors, boundary problems and regressions. Record the reviewer's judgment.
4. After the required comparison and review, select the corresponding report under **Manage versions** to activate the candidate.

These checks call model services. An integrity check or individual search provides technical verification only. See the [workflow guide](workflows.en.md).

## 19. Use the mobile layout

In portrait mode the home page uses two columns. The assistant and Simulation move conversation lists into a drawer to keep room for typing.

![Home, assistant and simulation at phone width](images/user-guide/en/mobile.png)

- Open the upper-left menu to choose a conversation or scenario. Tap the shaded area or select an item to return.
- Use the training progress control to reach the practice details. After a session, jump directly to the review and follow a quote back to its turn.
- Finish composing characters with your keyboard before sending. Paste and check longer materials line by line.
- Changing the interface language preserves the original material. The phone browser must be able to reach the application.

When the app runs on another computer, use your institution's controlled access method. On a phone, `127.0.0.1` addresses the phone itself.
