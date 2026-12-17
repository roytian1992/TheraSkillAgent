# Support V8 · 0.6.0rc1

This research candidate uses a local BGE-M3 service on 127.0.0.1 port 8081 and a separate private support-v8 directory. Use Python 3.11 or newer. From the directory containing the wheel and trusted resource archive run

```sh
python -m pip install ./theraskill_agent-0.6.0rc1-py3-none-any.whl
tar -xzf support-v8.private.tar.gz
export THERASKILL_V8_DIR="$PWD/support-v8"
theraskill-agent --help
```

Keep this variable in the environment of the service process. Configure the LLM separately according to the deployment guide. Restart after replacing resources. The ordinary support engine requires this directory or the support-v8 folder under its data root. Generic index management does not change this selection.

The private resource contains 3,199 filtered examples and 62 research cards. The existing built-in skill supplies the main guidance. The card is an optional prompt reference above an exploratory similarity threshold of 0.63. The model must check entry, skip and exit conditions. No automatic branch execution or clinical validation is implied. Risk routes bypass ordinary examples. Keep data, retrieved evidence and local profiles private.

For maintainers, run PYTHONPATH=. python scripts/TheraSkill/export_support_v8.py CLEAN_DIR ROUND7_CATALOG NEW_DIRECTORY with trusted local inputs. Set THERASKILL_V8_DIR and run python -m pytest tests/test_theraskill_support_v8.py for a local integration check.
