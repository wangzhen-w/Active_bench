"""Build a static, offline gallery from the task-view renders. No simulation imports."""

import argparse
from html import escape
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import yaml

from tasks.categories import CATEGORY_BY_CUE, CATEGORY_LABELS

STATES = {
    None: "仅换视角",
    "drawer": "展示状态 · 拉开抽屉",
    "printer": "展示状态 · 打开检修盖",
    "poise": "展示状态 · 移动游码后",
}


def photo(name, filename, title, detail="", state=None):
    url = f"{name}/{filename}"
    caption = f'<figcaption>{escape(detail)}</figcaption>' if detail else ""
    note = ""
    if state:
        note = f'<span class="state{" changed" if state != STATES[None] else ""}">{state}</span>'
    return f"""<figure>
    <div class="label">{title}{note}</div>
    <a class="photo" href="{url}" aria-label="查看原图 · {title}">
    <img src="{url}" width="640" height="480" alt="{title}" decoding="async"></a>
    {caption}</figure>"""


def article(record, spec, index):
    task = record["task"]
    category = CATEGORY_BY_CUE[record["kind"]]
    title = escape(record["title"])
    seed = record["seed"]
    shots = record["shots"]
    hero = photo(task, "cam_head.png", "初始观测 · 头部", spec["initial"])
    left = photo(task, "cam_left_wrist.png", "初始观测 · 左腕")
    right = photo(task, "cam_right_wrist.png", "初始观测 · 右腕")
    cues = []
    for i, shot in enumerate(shots):
        label = "关键线索" if i == 0 else "补充视角"
        cues.append(photo(task, shot["file"], label, shot["caption"], STATES[shot["state"]]))
    extra = "".join(cues[1:])
    layout = {1: "single", 2: "pair", 3: "series"}[len(cues)]
    return f"""
    <article id="{task}" data-kind="{category}" data-highlight="{spec.get('highlight', 1)}" class="{layout}">
      <div class="folio"><b>ACTIVE BENCH</b><span>视角图册　/　{index:02d}</span></div>
      <header>
        <div class="title"><span class="num">{index:02d}</span><h2>{title}</h2>
          <span class="kind">{CATEGORY_LABELS[category]}</span>
          <span class="id">{task}</span><span class="seed">seed {seed}</span></div>
        <p>{escape(spec["goal"])}</p>
      </header>
      <div class="main-pair">{hero}{cues[0]}</div>
      <div class="supplement">
        <div class="wrists">{left}{right}</div>
        <div class="instruction">
          <div class="label">评测原指令</div>
          <p lang="en">{escape(record["instruction"])}</p>
          <a class="metadata" href="{task}/views.json">查看相机参数与位姿 ↗</a>
        </div>
        {extra}
      </div>
      <footer>原始 RGB　640 × 480　·　默认光照与曝光　·　线索图使用相同的头部相机内参自由取景，展示状态由脚本设置。
        <b>{index:02d}</b></footer>
    </article>"""


def build(directory, archive=False, *, studio=False):
    specs = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text(encoding="utf-8"))
    files, examples, options, pages = [], [], [], []
    counts = dict.fromkeys(CATEGORY_LABELS, 0)
    for index, (name, spec) in enumerate(specs.items(), start=1):
        path = directory / name / "views.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["task"] != name or record["seed"] != spec["seed"] or record["title"] != spec["title"]:
            raise ValueError(f"Stale or incorrect gallery record at {path}")
        if not 1 <= len(record["shots"]) == len(spec["shots"]) <= 3:
            raise ValueError(f"Expected one to three views for {name}")
        models = record.get("examples", {})
        if {key: row["seed"] for key, row in models.items()} != spec.get("examples", {}).get("layouts", {}):
            raise ValueError(f"Stale instance views for {name}")
        for row in models.values():
            if row["file"] != f"model_{row['seed']}.png" or not (path.parent / row["file"]).is_file():
                raise ValueError(f"Missing or mismatched instance image for {name} layout {row['seed']}")
            examples.append(path.parent / row["file"])
        counts[CATEGORY_BY_CUE[record["kind"]]] += 1
        files.append(path)
        frames = [key+".png" for key in ("cam_head", "cam_left_wrist", "cam_right_wrist")]
        frames.extend(shot["file"] for shot in record["shots"])
        for filename in frames:
            source = directory / name / filename
            if not source.is_file():
                raise FileNotFoundError(source)
            files.append(source)
        options.append(f'<option value="{name}">{index:02d}　{escape(record["title"])}</option>')
        pages.append(article(record, spec, index))

    html = Path(__file__).with_name("task_gallery.html").read_text(encoding="utf-8")
    html = html.replace("<!--OPTIONS-->", "".join(options)).replace("<!--PAGES-->", "\n".join(pages))
    summary = f"{len(pages)} 项评测任务"
    html = html.replace("{{COUNT}}", summary).replace("{{SHOTS}}", str(len(files)-4*len(pages)))
    filters = [f'<button data-kind="all" aria-pressed="true">全部 {len(pages)}</button>']
    filters.extend(f'<button data-kind="{k}" aria-pressed="false">{v} {counts[k]}</button>'
                   for k, v in CATEGORY_LABELS.items() if counts[k])
    html = html.replace("<!--FILTERS-->", "".join(filters))
    if studio:
        html = html.replace("<!--STUDIO-->", '<a href="../index.html">查看房间与反光视频 ↗</a>')
    home = directory / "index.html"
    home.write_text(html, encoding="utf-8")
    if archive:
        # Keep PNG data intact. Only include files referenced by this build.
        with ZipFile(directory.with_suffix(".zip"), "w", compression=ZIP_STORED) as bundle:
            for file in [home, *files, *examples]:
                bundle.write(file, file.relative_to(directory.parent))
    print(home, f"{len(pages)} tasks, {len(files)-len(pages)} RGB frames.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--zip", action="store_true")
    args = parser.parse_args()
    build(args.directory, args.zip)
