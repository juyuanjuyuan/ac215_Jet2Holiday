"""M3-03 Vertex AI pipeline (KFP v2): prepare (leakage gate) -> train -> evaluate (quality gate) -> export to models/<run_id>/ (create-only).
Every step runs `python -m src.predict.steps <step>` in the predict-train image (src/predict/Dockerfile.train); a failed gate exits 1 and
stops the pipeline. Budget and rules: ADR-0026 (CPU only, USD 10 for all M3-03 runs, each submission confirmed by the M3-03 owner).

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
LABELS = f"/gcs/{BUCKET}/labels/labels_20261106_r1/labels.parquet"
PIPELINE_ROOT = f"gs://{BUCKET}/runs/vertex_pipelines"        # KFP's intermediate artifacts (ADR-0017 runs/ prefix, create-only)
JOB_SA = "663206877183-compute@developer.gserviceaccount.com"  # same identity as the custom job (deploy/vertex/README.md)
STEP_TIMEOUT = 1800  # seconds, ADR-0026's 30-minute maximum; KFP 2.18 has no per-task timeout, so the step's own command enforces it
# coreutils `timeout` (in the python:3.13-slim image) stops the step after STEP_TIMEOUT s (exit 124, the pipeline fails). It bounds the
# step's run time, not Vertex's machine provisioning before it.
STEPS = ["timeout", "--kill-after=30", str(STEP_TIMEOUT),
         "uv", "run", "--project", "src/predict", "--no-sync", "python", "-m", "src.predict.steps"]
WANDB = {"WANDB_MODE": "offline", "WANDB_ENTITY": "emilyliu-harvard-university", "WANDB_PROJECT": "claimledger"}


def build(image: str):
    """The pipeline function for one image (KFP needs the image as a literal at compile time)."""

    @dsl.container_component
    def prepare(labels: str, prepared: dsl.Output[dsl.Dataset]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=["prepare", "--labels", labels, "--out", prepared.path])

    @dsl.container_component
    def train(labels: str, run_id: str, seed: str, artifact_uri: str, prepared: dsl.Input[dsl.Dataset], model: dsl.Output[dsl.Model]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "train", "--labels", labels, "--prepared", prepared.path, "--out", model.path, "--run-id", run_id, "--seed", seed,
            "--artifact-uri", artifact_uri])

    @dsl.container_component
    def evaluate(model: dsl.Input[dsl.Model], evaluation: dsl.Output[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=["evaluate", "--model", model.path, "--out", evaluation.path])

    @dsl.container_component
    def export(dest: str, prepared: dsl.Input[dsl.Dataset], model: dsl.Input[dsl.Model], evaluation: dsl.Input[dsl.Artifact]):
        return dsl.ContainerSpec(image=image, command=STEPS, args=[
            "export", "--prepared", prepared.path, "--model", model.path, "--evaluation", evaluation.path, "--dest", dest])

    @dsl.pipeline(name="claimledger-predictor-train", description="M3-03: prepare (leakage gate) -> train -> evaluate -> export")
    def pipeline(run_id: str, labels: str = LABELS, seed: str = "20261017"):
        # seed is a string: Vertex AI formats integer parameters as floats (20261017 -> "2.0261e+07")
        dest = f"/gcs/{BUCKET}/models/{run_id}"
        p = prepare(labels=labels).set_display_name("prepare: leakage gate")
        t = train(labels=labels, run_id=run_id, seed=seed, artifact_uri=f"gs://{BUCKET}/models/{run_id}",
                  prepared=p.outputs["prepared"]).set_display_name("train: placeholder model")
        for k, v in WANDB.items():
            t.set_env_variable(k, v)
        e = evaluate(model=t.outputs["model"]).set_display_name("evaluate: quality gate")
        x = export(dest=dest, prepared=p.outputs["prepared"], model=t.outputs["model"], evaluation=e.outputs["evaluation"])
        x.set_display_name("export: models/<run_id>")
        for task in (p, t, e, x):
            task.set_caching_options(False)
            task.set_cpu_limit("2").set_memory_limit("8G")

    return pipeline


def compile_to(image: str, out: Path) -> Path:
    compiler.Compiler().compile(build(image), str(out))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["compile", "submit"])
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", type=Path, default=None, help="compile: output JSON")
    ap.add_argument("--run-id", default=None, help="submit: the model run id (models/<run_id>/ must not exist)")
    ap.add_argument("--labels", default=LABELS, help="submit: the label store, as a /gcs/ path")
    ap.add_argument("--seed", default="20261017", help="submit: the training seed (an integer, passed as a string)")
    args = ap.parse_args(argv)
    if args.action == "compile":
        out = compile_to(args.image, args.out or Path("pipeline.json"))
        print(f"compiled {out}")
        return 0
    if not args.run_id:
        ap.error("submit needs --run-id")
    if not args.labels.startswith(f"/gcs/{BUCKET}/labels/") or not args.seed.isdigit():
        ap.error("--labels must be /gcs/<bucket>/labels/... and --seed a non-negative integer")
    from google.cloud import aiplatform
    spec = compile_to(args.image, Path(tempfile.mkdtemp()) / "pipeline.json")
    aiplatform.init(project=PROJECT, location=REGION)
    job = aiplatform.PipelineJob(display_name=f"claimledger-{args.run_id}", template_path=str(spec), pipeline_root=PIPELINE_ROOT,
                                 parameter_values={"run_id": args.run_id, "labels": args.labels, "seed": args.seed}, enable_caching=False,
                                 labels={"task": "m3-03", "model": "placeholder"})
    job.submit(service_account=JOB_SA)
    print(f"labels {args.labels}, seed {args.seed}")
    print(f"submitted {job.resource_name}\nconsole {job._dashboard_uri()}\noutput gs://{BUCKET}/models/{args.run_id}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
