# Deploy RTI Sahayak to Google Cloud Run (asia-south1)
$ErrorActionPreference = "Stop"

$ProjectId = "maitri-clinical-ai-2026"
$Region = "asia-south1"
$ServiceName = "rti-sahayak"
$ServiceAccount = "rti-sahayak-sa@maitri-clinical-ai-2026.iam.gserviceaccount.com"
$BucketName = "maitri-clinical-ai-2026-rti-storage"

gcloud.cmd run deploy $ServiceName `
  --source=. `
  --project=$ProjectId `
  --region=$Region `
  --service-account=$ServiceAccount `
  --allow-unauthenticated `
  --min-instances=0 `
  --max-instances=3 `
  --timeout=900 `
  --session-affinity `
  --memory=512Mi `
  --cpu=1 `
  --set-env-vars="ENVIRONMENT=production,GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$ProjectId,GOOGLE_CLOUD_LOCATION=$Region,GCS_BUCKET_NAME=$BucketName,GEMINI_FLASH_MODEL=gemini-3.5-flash,GEMINI_LIVE_MODEL=gemini-3.8-live" `
  --quiet

$Url = gcloud.cmd run services describe $ServiceName `
  --project=$ProjectId `
  --region=$Region `
  --format="value(status.url)" `
  --quiet

Write-Host "Deployed URL: $Url" -ForegroundColor Green
