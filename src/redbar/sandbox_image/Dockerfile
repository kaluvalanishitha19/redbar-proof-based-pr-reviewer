# The only image untrusted pull request code ever runs in.
# It holds Python, pinned pytest and Redbar's result reporter. Nothing else.
FROM python:3.12-slim

RUN pip install --no-cache-dir pytest==9.2.0

COPY redbar_reporter.py /redbar/redbar_reporter.py

# /work is the repo snapshot (mounted read-only), /redbar holds the reporter.
# No bytecode files: the filesystem is read-only. HOME points at the temp folder.
ENV PYTHONPATH=/work:/redbar \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp

USER 65534:65534
WORKDIR /work
