# Support V8 · 0.6.0rc3

This research candidate uses a local BGE-M3 service on 127.0.0.1 port 8081 and a separate private support-v8 directory. Use Python 3.11 or newer. From the directory containing the wheel and trusted resource archive run

```sh
python -m pip install ./theraskill_agent-0.6.0rc3-py3-none-any.whl
tar -xzf support-v8.private.tar.gz
export THERASKILL_V8_DIR="$PWD/support-v8"
theraskill-agent --help
```

Keep this variable in the environment of the service process. Configure the LLM separately according to the deployment guide. Restart after replacing resources. The ordinary support engine requires this directory or the support-v8 folder under its data root. Generic index management does not change this selection.

The private resource contains 3,199 filtered examples and 62 research cards. The existing built-in skill supplies the main guidance. The card is an optional prompt reference above an exploratory similarity threshold of 0.63. The model must check entry, skip and exit conditions. No automatic branch execution or clinical validation is implied. Risk routes bypass ordinary examples. Keep data, retrieved evidence and local profiles private.

For maintainers, run PYTHONPATH=. python scripts/TheraSkill/export_support_v8.py CLEAN_DIR ROUND7_CATALOG NEW_DIRECTORY with trusted local inputs. Set THERASKILL_V8_DIR and run python -m pytest tests/test_theraskill_support_v8.py for a local integration check.

RC2 requires support-v8-joint. Each of 166 steps has an editorial move preference. Links are unreviewed retrieval candidates selected by matching that move and BGE-M3 similarity. Query neighbors can boost a card and the chosen step reranks examples. The support turn trace stores a proposed step, never proof that the intervention happened. Explicit continuation can advance one step. Refusal, listening requests and repair take precedence. The 212 branch descriptions are stored for inspection only. No clinical efficacy or automated branch execution is implied.

The selected card now reports `current_move`, `step_link_count`, `returned_step_link_count` and `step_link_status`. A step can have candidate links that were not returned in the final evidence list, or it can have no linked candidate at all. These states are exposed as retrieval warnings and must be scored separately. A card without a linked example is an editorial instruction, not evidence that the step is supported by the knowledge release.
