Saved labeling responses, one file per sample form, recorded by a live `make eval` run (paid, run by a person).
`tests/test_sample_replays.py` and `make eval-replay` replay them for free. Each file names the model and
prompt version that produced it; re-record after changing the prompt (`PROMPT_VERSION` in app/ingest/labeling.py).
