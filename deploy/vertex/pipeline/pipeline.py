"""M3-03 Vertex AI pipeline (KFP v2): prepare (leakage gate) -> train -> evaluate (quality gate) -> gate (promotion gate, M5-03,
ADR-0047: against the model the newest pointer names) -> export to models/<run_id>/ (create-only) -> promote (a new pointer).
Every step runs `python -m src.predict.steps <step>` in the predict-train image (src/predict/Dockerfile.train); a failed gate exits 1 and
stops the pipeline. Budget and rules: ADR-0026 (CPU only, USD 10 for all M3-03 runs, each submission confirmed by the M3-03 owner).
The train step trains the M3-04 v0 predictor (src/predict/predictor.py) on the label store, its processed run and the extraction records.

  uv run --project deploy/vertex/pipeline python deploy/vertex/pipeline/pipeline.py compile --image <uri> --out pipeline.json
  uv run --project deploy/vertex/pipeline python deploy/vertex/pipeline/pipeline.py submit  --image <uri> --run-id <id>   [SIDE EFFECT]

Usually called through deploy/vertex/train.sh pipeline-compile | pipeline-submit.
"""

import argparse
import sys
import tempfile
from pathlib import Path

from kfp import compiler, dsl

PROJECT, REGION, BUCKET = "ac215-508218", "us-central1", "claimledger"
# Defaults; train.sh passes its PROJECT, REGION, BUCKET and JOB_SA. Labels default to /gcs/<bucket>/labels/labels_20261106_r1/; KFP's
# intermediate artifacts go to gs://<bucket>/runs/vertex_pipelines (ADR-0017 runs/ prefix, create-only).
JOB_SA = "663206877183-compute@developer.gserviceaccount.com"  # same identity as the custom job (deploy/vertex/README.md)
STEP_TIMEOUT = 1800  # seconds, ADR-0026's 30-minute maximum; KFP 2.18 has no per-task timeout, so the step's own command enforces it
# coreutils `timeout` (in the python:3.13-slim image) stops the step after STEP_TIMEOUT s (exit 124, the pipeline fails). It bounds the
# step's run time, not Vertex's machine provisioning before it.
STEPS = ["timeout", "--kill-after=30", str(STEP_TIMEOUT),
         "uv", "run", "--project", "src/predict", "--no-sync", "python", "-m", "src.predict.steps"]
WANDB = {"WANDB_MODE": "offline", "WANDB_ENTITY": "emilyliu-harvard-university", "WANDB_PROJECT": "claimledger"}
# The M3-04 predictor's other inputs (data_versions.yaml): the label store's processed run and the three extraction runs, as /gcs paths.
PROCESSED_RUN = "proc_20261104_r1"
RECORDS = "extractions/ext_doc_v1*/shard_*/shard_*.records.jsonl"   # ext_doc_v1, ext_doc_v1_d25, ext_doc_v1_d25b: 11 record files
POINTERS = "models/_pointers/predictor"   # M5-03: one pointer object per promotion; the newest names the model in service
DECISIONS = "runs/ml_workflow"            # M5-03.2: every gate decision, create-only (ADR-0017 runs/ prefix)


def gcs_inputs(bucket: str) -> dict:
    return {"processed_dir": f"/gcs/{bucket}/processed/{PROCESSED_RUN}", "records": f"/gcs/{bucket}/{RECORDS}"}


def build(image: str, bucket: str = BUCKET):
    """The pipeline function for one image and bucket (KFP needs both as literals at compile time)."""

    @dsl.container_component
    def prepare(labels: str, prepared: dsl.Output[dsl.Dataset]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=["prepare", "--labels", labels, "--out", prepared.path])

    @dsl.container_component
    def train(labels: str, processed_dir: str, records: str, run_id: str, seed: str, withdrawn: str, artifact_uri: str,
              prepared: dsl.Input[dsl.Dataset], model: dsl.Output[dsl.Model]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "train", "--labels", labels, "--prepared", prepared.path, "--out", model.path, "--run-id", run_id, "--seed", seed,
            "--artifact-uri", artifact_uri, "--processed-dir", processed_dir, "--records", records, "--withdrawn", withdrawn])

    @dsl.container_component
    def evaluate(model: dsl.Input[dsl.Model], evaluation: dsl.Output[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=["evaluate", "--model", model.path, "--out", evaluation.path])

    @dsl.container_component
    def gate(labels: str, processed_dir: str, records: str, pointers: str, models_root: str, record_dir: str, model: dsl.Input[dsl.Model],
             evaluation: dsl.Input[dsl.Artifact], gate: dsl.Output[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "gate", "--candidate", model.path, "--pointers", pointers, "--models-root", models_root, "--labels", labels,
            "--processed-dir", processed_dir, "--records", records, "--out", gate.path, "--record-dir", record_dir])

    @dsl.container_component
    def promote(pointers: str, model: dsl.Input[dsl.Model], gate: dsl.Input[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "promote", "--model", model.path, "--gate", gate.path, "--pointers", pointers])

    @dsl.container_component
    def export(dest: str, prepared: dsl.Input[dsl.Dataset], model: dsl.Input[dsl.Model], evaluation: dsl.Input[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "export", "--prepared", prepared.path, "--model", model.path, "--evaluation", evaluation.path, "--dest", dest])

    @dsl.pipeline(name="claimledger-predictor-train",
                  description="M3-03/M5-03: prepare (leakage gate) -> train -> evaluate -> gate (promotion) -> export -> promote")
    def pipeline(run_id: str, labels: str = f"/gcs/{bucket}/labels/labels_20261106_r1/labels.parquet", seed: str = "20261017",
                 processed_dir: str = gcs_inputs(bucket)["processed_dir"], records: str = gcs_inputs(bucket)["records"],
                 withdrawn: str = "reported_value"):
        # seed is a string: Vertex AI formats integer parameters as floats (20261017 -> "2.0261e+07")
        dest = f"/gcs/{bucket}/models/{run_id}"
        pointers, models_root = f"/gcs/{bucket}/{POINTERS}", f"/gcs/{bucket}/models"
        p = prepare(labels=labels).set_display_name("prepare: leakage gate")
        t = train(labels=labels, processed_dir=processed_dir, records=records, run_id=run_id, seed=seed, withdrawn=withdrawn,
                  artifact_uri=f"gs://{bucket}/models/{run_id}", prepared=p.outputs["prepared"]).set_display_name("train: M3-04 predictor")
        for k, v in WANDB.items():
            t.set_env_variable(k, v)
        e = evaluate(model=t.outputs["model"]).set_display_name("evaluate: quality gate")
        # M5-03.2: the decision (promotion or rejection) is also written create-only to runs/ml_workflow/<run_id>/gate.json
        g = gate(labels=labels, processed_dir=processed_dir, records=records, pointers=pointers, models_root=models_root,
                 record_dir=f"/gcs/{bucket}/{DECISIONS}/{run_id}", model=t.outputs["model"],
                 evaluation=e.outputs["evaluation"]).set_display_name("gate: promotion (ADR-0047)")
        for k, v in WANDB.items():
            g.set_env_variable(k, v)
        x = export(dest=dest, prepared=p.outputs["prepared"], model=t.outputs["model"], evaluation=e.outputs["evaluation"]).after(g)
        x.set_display_name("export: models/<run_id>")
        r = promote(pointers=pointers, model=t.outputs["model"], gate=g.outputs["gate"]).after(x)
        r.set_display_name("promote: new pointer")
        for task in (p, t, e, g, x, r):
            task.set_caching_options(False)
            task.set_cpu_limit("2").set_memory_limit("8G")

    return pipeline


def compile_to(image: str, out: Path, bucket: str = BUCKET) -> Path:
    compiler.Compiler().compile(build(image, bucket), str(out))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["compile", "submit"])
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", type=Path, default=None, help="compile: output JSON")
    ap.add_argument("--run-id", default=None, help="submit: the model run id (models/<run_id>/ must not exist)")
    ap.add_argument("--labels", default=None, help="submit: the label store, as a /gcs/<bucket>/labels/... path (default labels_20261106_r1)")
    ap.add_argument("--seed", default="20261017", help="submit: the training seed (an integer, passed as a string)")
    ap.add_argument("--processed-dir", default=None, help=f"submit: the processed run, /gcs/<bucket>/processed/... (default {PROCESSED_RUN})")
    ap.add_argument("--records", default=None, help=f"submit: the extraction record files, a /gcs/<bucket>/extractions/... glob (default {RECORDS})")
    ap.add_argument("--withdrawn", default="reported_value", choices=("drop", "not_fulfilled", "reported_value"),
                    help="submit: the predictor's withdrawn handling (default reported_value, the frozen A0's)")
    # train.sh passes its PROJECT, REGION, BUCKET and JOB_SA here, so an override reaches the pipeline as it reaches the custom job
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--bucket", default=BUCKET, help="compile and submit: the bucket for labels, models/ and the pipeline root")
    ap.add_argument("--service-account", default=JOB_SA)
    args = ap.parse_args(argv)
    if args.action == "compile":
        out = compile_to(args.image, args.out or Path("pipeline.json"), args.bucket)
        print(f"compiled {out}")
        return 0
    if not args.run_id:
        ap.error("submit needs --run-id")
    labels = args.labels or f"/gcs/{args.bucket}/labels/labels_20261106_r1/labels.parquet"
    if not labels.startswith(f"/gcs/{args.bucket}/labels/") or not args.seed.isdigit():
        ap.error(f"--labels must be /gcs/{args.bucket}/labels/... and --seed a non-negative integer")
    processed_dir = args.processed_dir or gcs_inputs(args.bucket)["processed_dir"]
    records = args.records or gcs_inputs(args.bucket)["records"]
    if not processed_dir.startswith(f"/gcs/{args.bucket}/processed/") or not records.startswith(f"/gcs/{args.bucket}/extractions/"):
        ap.error(f"--processed-dir must be /gcs/{args.bucket}/processed/... and --records /gcs/{args.bucket}/extractions/...")
    from google.cloud import aiplatform
    spec = compile_to(args.image, Path(tempfile.mkdtemp()) / "pipeline.json", args.bucket)
    aiplatform.init(project=args.project, location=args.region)
    job = aiplatform.PipelineJob(display_name=f"claimledger-{args.run_id}", template_path=str(spec), pipeline_root=f"gs://{args.bucket}/runs/vertex_pipelines",
                                 parameter_values={"run_id": args.run_id, "labels": labels, "seed": args.seed,
                                                   "processed_dir": processed_dir, "records": records, "withdrawn": args.withdrawn},
                                 enable_caching=False,
                                 labels={"task": "m3-03", "model": "m3-04-v0"})
    job.submit(service_account=args.service_account)
    print(f"project {args.project}, region {args.region}, service account {args.service_account}, labels {labels}, seed {args.seed}, "
          f"processed {processed_dir}, records {records}")
    print(f"submitted {job.resource_name}\nconsole {job._dashboard_uri()}\noutput gs://{args.bucket}/models/{args.run_id}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
