"use client";
import { useEffect, useRef, useState } from "react";
import { chartSegments, displayValue, type Observation } from "./data";
export default function Chart({
  rows,
  frequency,
  title,
  unit = "%",
  calendar = "calendar",
}: {
  rows: Observation[];
  frequency: string;
  title: string;
  unit?: string;
  calendar?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null),
    wrapper = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState<Observation | null>(null);
  const valid = rows.filter((row) => row.value !== null);
  useEffect(() => {
    const element = canvas.current,
      box = wrapper.current;
    if (!element || !box) return;
    function draw() {
      if (!element || !box) return;
      const width = box.clientWidth,
        height = 300,
        scale = window.devicePixelRatio || 1;
      element.width = width * scale;
      element.height = height * scale;
      const context = element.getContext("2d");
      if (!context || !rows.length) return;
      context.scale(scale, scale);
      const styles = getComputedStyle(document.documentElement);
      const lineColor = styles.getPropertyValue("--chart-line").trim();
      const gridColor = styles.getPropertyValue("--chart-grid").trim();
      const labelColor = styles.getPropertyValue("--chart-label").trim();
      const left = unit === "%" ? 44 : 76,
        right = width - 14,
        top = 18,
        bottom = height - 34;
      const values = rows
        .filter((row) => row.value !== null)
        .map((row) => Number(row.value));
      if (!values.length) return;
      const min = Math.min(...values),
        max = Math.max(...values),
        padding = Math.max((max - min) * 0.15, 0.2);
      const low = min - padding,
        high = max + padding;
      const first = Date.parse(rows[0].observation_date),
        last = Date.parse(rows[rows.length - 1].observation_date);
      const x = (row: Observation) =>
        left +
        ((Date.parse(row.observation_date) - first) / (last - first || 1)) *
          (right - left);
      const y = (row: Observation) =>
        bottom - ((Number(row.value) - low) / (high - low)) * (bottom - top);
      context.font = "11px system-ui";
      context.textAlign = "right";
      for (let tick = 0; tick <= 4; tick++) {
        const value = low + ((high - low) * tick) / 4,
          position = bottom - (tick / 4) * (bottom - top);
        context.strokeStyle = gridColor;
        context.lineWidth = 1;
        context.beginPath();
        context.moveTo(left, position);
        context.lineTo(right, position);
        context.stroke();
        context.fillStyle = labelColor;
        context.fillText(value.toFixed(2), left - 9, position + 4);
      }
      for (const segment of chartSegments(rows, frequency, calendar)) {
        context.strokeStyle = lineColor;
        context.lineWidth = 2;
        context.beginPath();
        segment.forEach((row, index) => {
          if (!index) context.moveTo(x(row), y(row));
          else context.lineTo(x(row), y(row));
        });
        context.stroke();
        if (segment.length === 1) {
          context.fillStyle = lineColor;
          context.beginPath();
          context.arc(x(segment[0]), y(segment[0]), 3, 0, Math.PI * 2);
          context.fill();
        }
      }
      if (selected) {
        const positionX = x(selected);
        context.save();
        context.strokeStyle = labelColor;
        context.lineWidth = 1;
        context.setLineDash([4, 4]);
        context.beginPath();
        context.moveTo(positionX, top);
        context.lineTo(positionX, bottom);
        if (selected.value !== null) {
          const positionY = y(selected);
          context.moveTo(left, positionY);
          context.lineTo(right, positionY);
        }
        context.stroke();
        context.setLineDash([]);
        if (selected.value !== null) {
          context.beginPath();
          context.arc(positionX, y(selected), 5, 0, Math.PI * 2);
          context.fillStyle = styles.backgroundColor;
          context.fill();
          context.strokeStyle = lineColor;
          context.lineWidth = 2;
          context.stroke();
        }
        const label = selected.observation_date + " · " +
          (selected.value === null ? "결측" : displayValue(selected.value, unit) + " " + unit);
        const labelWidth = Math.min(context.measureText(label).width + 16, right - left);
        const labelX = Math.max(left, Math.min(positionX - labelWidth / 2, right - labelWidth));
        context.fillStyle = styles.backgroundColor;
        context.fillRect(labelX, top, labelWidth, 24);
        context.strokeStyle = gridColor;
        context.lineWidth = 1;
        context.strokeRect(labelX, top, labelWidth, 24);
        context.fillStyle = labelColor;
        context.textAlign = "left";
        context.fillText(label, labelX + 8, top + 16, labelWidth - 16);
        context.restore();
      }
      context.textAlign = "left";
      context.fillStyle = labelColor;
      context.fillText(rows[0].observation_date, left, height - 9);
      context.textAlign = "right";
      context.fillText(
        rows[rows.length - 1].observation_date,
        right,
        height - 9,
      );
    }
    const observer = new ResizeObserver(draw);
    observer.observe(box);
    draw();
    return () => observer.disconnect();
  }, [rows, frequency, selected, unit, calendar]);
  function inspect(clientX: number) {
    const box = canvas.current?.getBoundingClientRect();
    if (!box || !rows.length) return;
    const left = unit === "%" ? 44 : 76;
    const fraction = Math.max(
      0,
      Math.min(1, (clientX - box.left - left) / (box.width - left - 14)),
    );
    const first = Date.parse(rows[0].observation_date),
      last = Date.parse(rows[rows.length - 1].observation_date),
      target = first + fraction * (last - first);
    const nearest = rows.reduce((best, row) =>
      Math.abs(Date.parse(row.observation_date) - target) <
      Math.abs(Date.parse(best.observation_date) - target)
        ? row
        : best,
    );
    setSelected(nearest);
  }
  return (
    <div ref={wrapper} className="chart">
      {valid.length ? (
        <canvas
          ref={canvas}
          role="img"
          aria-label={`${title}, 단위 ${unit}. 관측값은 아래 표에서 확인할 수 있습니다.`}
          onPointerMove={(event) => inspect(event.clientX)}
          onPointerDown={(event) => inspect(event.clientX)}
          onPointerLeave={(event) => {
            if (event.pointerType === "mouse") setSelected(null);
          }}
          onPointerCancel={() => setSelected(null)}
        />
      ) : (
        <p className="empty">이 기간에 숫자 관측값이 없습니다.</p>
      )}
      <p className="chart-readout">
        {selected ? (
          <>
            <time>{selected.observation_date}</time>
            <strong>
              {selected.value === null ? "결측" : displayValue(selected.value, unit) + " " + unit}
            </strong>
          </>
        ) : (
          <span>차트를 터치하거나 포인터를 움직여 관측값을 확인하세요.</span>
        )}
      </p>
    </div>
  );
}
