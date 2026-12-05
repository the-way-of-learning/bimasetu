#!/bin/bash
# Deploys the public BimaSetu demo to Cloud Run, scaled to zero when idle.
#
# Run from the repository root in Cloud Shell (or anywhere gcloud is logged
# in), in a project with billing enabled:
#   bash deploy/cloudrun/deploy.sh
#
# Creates, if missing: the APIs, an Artifact Registry repo, a Cloud Storage
# bucket for /data (SQLite + recordings, so sales survive scale-to-zero), the
# `gemini-api-key` secret (asked for with hidden input) and a service account
# that can read only that secret and that bucket. Safe to run again: it then
# just builds and rolls out a new revision.
set -euo pipefail

PROJECT=$(gcloud config get-value project 2>/dev/null)
REGION=${REGION:-asia-south1}
SERVICE=${SERVICE:-bimasetu}
REPO=bimasetu
BUCKET=${BUCKET:-$PROJECT-bimasetu-data}
SA=bimasetu-run@$PROJECT.iam.gserviceaccount.com
IMAGE=$REGION-docker.pkg.dev/$PROJECT/$REPO/$SERVICE

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com

gcloud artifacts repositories describe $REPO --location=$REGION >/dev/null 2>&1 \
  || gcloud artifacts repositories create $REPO --location=$REGION \
       --repository-format=docker

gcloud storage buckets describe gs://$BUCKET >/dev/null 2>&1 \
  || gcloud storage buckets create gs://$BUCKET --location=$REGION \
       --uniform-bucket-level-access --public-access-prevention

if ! gcloud secrets describe gemini-api-key >/dev/null 2>&1; then
  read -rsp "Gemini API key (input hidden): " KEY
  echo
  printf '%s' "$KEY" | gcloud secrets create gemini-api-key --data-file=-
  unset KEY
fi

gcloud iam service-accounts describe $SA >/dev/null 2>&1 \
  || gcloud iam service-accounts create bimasetu-run \
       --display-name="BimaSetu Cloud Run"

# A new service account takes a few seconds to be visible to every API.
retry() {
  for i in 1 2 3 4 5 6; do
    "$@" >/dev/null && return 0
    echo "Retrying in 10 s ($i/6)..." >&2
    sleep 10
  done
  return 1
}
retry gcloud secrets add-iam-policy-binding gemini-api-key \
  --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor \
  --condition=None
retry gcloud storage buckets add-iam-policy-binding gs://$BUCKET \
  --member=serviceAccount:$SA --role=roles/storage.objectUser

gcloud builds submit --config deploy/cloudrun/cloudbuild.yaml \
  --substitutions=_IMAGE=$IMAGE .

# min-instances=0: no instance (and no cost) while nobody uses it; the next
# request starts one in a few seconds. max-instances=1: live state is
# in-process. no-cpu-throttling: the sale pipeline keeps working between
# requests. timeout=3600: a live sale holds its WebSocket for up to an hour.
gcloud run deploy $SERVICE --image=$IMAGE --region=$REGION \
  --service-account=$SA --allow-unauthenticated \
  --min-instances=0 --max-instances=1 --concurrency=200 \
  --cpu=1 --memory=1Gi --no-cpu-throttling --timeout=3600 \
  --execution-environment=gen2 \
  --add-volume="name=data,type=cloud-storage,bucket=$BUCKET,mount-options=uid=10001;gid=10001" \
  --add-volume-mount=volume=data,mount-path=/data \
  --set-secrets=GEMINI_API_KEY=gemini-api-key:latest \
  --set-env-vars=AI_PROVIDER=gemini,GEMINI_ANALYSIS_MODEL=gemini-3.8-flash,GEMINI_INSIGHTS_MODEL=gemini-3.8-flash

URL=$(gcloud run services describe $SERVICE --region=$REGION \
  --format='value(status.url)')
# The customer's verification link is built from PUBLIC_APP_URL.
gcloud run services update $SERVICE --region=$REGION \
  --update-env-vars=PUBLIC_APP_URL=$URL >/dev/null
echo "BimaSetu is at $URL"
