# Support V8 · 0.6.0rc4.dev1

This research candidate uses a local BGE-M3 service on 127.0.0.1 port 8081 and a separate private support-v8 directory. Use Python 3.11 or newer. From the directory containing the wheel and trusted resource archive run

```sh
python -m pip install ./theraskill_agent-0.6.0rc4.dev1-py3-none-any.whl
tar -xzf support-v8.private.tar.gz
export THERASKILL_V8_DIR="$PWD/support-v8"
theraskill-agent --help
```

Keep this variable in the environment of the service process. Configure the LLM separately according to the deployment guide. Restart after replacing resources. The ordinary support engine requires this directory or the support-v8 folder under its data root. Generic index management does not change this selection.

The private resource contains 3,199 filtered examples and 62 research cards. The existing built-in skill supplies the main guidance. The card is an optional prompt reference above an exploratory similarity threshold of 0.63. The model must check entry, skip and exit conditions. No automatic branch execution or clinical validation is implied. Risk routes bypass ordinary examples. Keep data, retrieved evidence and local profiles private.

For maintainers, run PYTHONPATH=. python scripts/TheraSkill/export_support_v8.py CLEAN_DIR ROUND7_CATALOG NEW_DIRECTORY with trusted local inputs. Set THERASKILL_V8_DIR and run python -m pytest tests/test_theraskill_support_v8.py for a local integration check.

RC2 requires support-v8-joint. Each of 166 steps has an editorial move preference. Links are unreviewed retrieval candidates selected by matching that move and BGE-M3 similarity. Query neighbors can boost a card and the chosen step reranks examples. The support turn trace stores a proposed step, never proof that the intervention happened. Explicit continuation can advance one step. Refusal, listening requests and repair take precedence. The 212 branch descriptions are stored for inspection only. No clinical efficacy or automated branch execution is implied.

The selected card now reports `current_move`, `step_link_count`, `returned_step_link_count` and `step_link_status`. A step can have candidate links that were not returned in the final evidence list, or it can have no linked candidate at all. These states are exposed as retrieval warnings and must be scored separately. A card without a linked example is an editorial instruction, not evidence that the step is supported by the knowledge release.

## Reproducibility for the supervision study

The V8 manifest identifies support chat resources. The training judge has a separate retrieval path. Installing support-v8 alone does not supply teaching cards to the judge. A course may pin references. The research runner must verify the actual input and the selected teaching snapshot.

The bundled settings do not request a 512-token thinking budget. The local Qwen service can return reasoning when the request omits a thinking control. For a run that requires explicit reasoning, set the boolean `enable_thinking` in the LLM block for the compatible Qwen service. Set `seed` there when the study specifies one. The client sends `chat_template_kwargs.enable_thinking` and `seed` only when set. Check `reasoning_present`, `finish_reason`, the response model and the actual token ceiling on each HTTP attempt. A reasoning signal does not establish its token budget.

Use one directory per case, condition, release and replicate. The judge resolves the current evidence on each invocation. Stage reuse requires the same model controls, guidance, evidence, retrieval provenance and task input. Bind the full run manifest and arm via `checkpoint_scope` for independent replicates. Reused stages appear in `provenance.checkpoint_hits`. Version 1 stage files remain untouched and are not reused.
