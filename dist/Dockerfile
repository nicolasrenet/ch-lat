#syntax=docker/dockerfile:1

FROM python:3.10-slim

WORKDIR /alignment-flask

COPY ../templates ../static ../bin ../charter_annotation.py ../fsdb.py ../run.sh /alignment-flask
COPY ../templates/ /alignment-flask/templates
COPY ../static/ /alignment-flask/static
COPY ../requirements.txt /alignment-flask
COPY ../bin/compile_transcription.py /alignment-flask/bin

RUN pip3 install --upgrade pip && pip install --no-cache-dir -r /alignment-flask/requirements.txt
RUN ls -l /alignment-flask

CMD ["python3","-m","flask","--app","charter_annotation","run","-h","0.0.0.0", "-p", "5001"] 

