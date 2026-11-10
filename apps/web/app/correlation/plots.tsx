"use client";

import { useEffect, useRef, useState } from "react";
import { coefficient, monthlySegments, type Analysis } from "./data";

type Point = { month: string; x: number; y: number | null };
type Track = { label: string; color: string; points: Point[] };

export default function AnalysisPlot({
  analysis,
  kind,
  xLabel,
  yLabel,
  unit,
}: {
  analysis: Analysis;
  kind: "comparison" | "scatter" | "rolling";
  xLabel: string;
  yLabel: string;
  unit: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [readout, setReadout] = useState("");
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const inspect = useRef<(clientX: number, clientY: number) => void>(() => {});
  const isScatter = kind === "scatter";
  const isRolling = kind === "rolling";
  const title = isScatter
    ? "두 지표의 산점도"
    : isRolling
      ? "이동 상관관계"
      : "월별 비교";
  const firstLabel = isRolling ? "Pearson" : xLabel;
  const secondLabel = isRolling ? "Spearman" : yLabel;

  useEffect(() => {
    const element = canvas.current;
    const container = box.current;
    if (!element || !container) return;

    function draw() {
      if (!element || !container) return;
      const context = element.getContext("2d");
      if (!context) return;
      const width = container.clientWidth;
      const height = 270;
      const ratio = window.devicePixelRatio || 1;
      element.width = width * ratio;
      element.height = height * ratio;
      context.scale(ratio, ratio);
      const styles = getComputedStyle(document.documentElement);
      const primary = styles.getPropertyValue("--chart-line").trim();
      const secondary = "#405b70";
      const labelColor = styles.getPropertyValue("--chart-label").trim();
      const grid = styles.getPropertyValue("--chart-grid").trim();
      const tracks: Track[] = isRolling
        ? [
            {
              label: "Pearson",
              color: primary,
              points: analysis.rolling.map((row) => ({
                month: row.month,
                x: Date.parse(row.month),
                y: row.pearson,
              })),
            },
            {
              label: "Spearman",
              color: secondary,
              points: analysis.rolling.map((row) => ({
                month: row.month,
                x: Date.parse(row.month),
                y: row.spearman,
              })),
            },
          ]
        : isScatter
          ? [
              {
                label: "관측",
                color: primary,
                points: analysis.pairs.map((row) => ({
                  month: row.month,
                  x: row.x,
                  y: row.y,
                })),
              },
            ]
          : [
              {
                label: xLabel,
                color: primary,
                points: analysis.pairs.map((row) => ({
                  month: row.month,
                  x: Date.parse(row.month),
                  y: row.x,
                })),
              },
              {
                label: yLabel,
                color: secondary,
                points: analysis.pairs.map((row) => ({
                  month: row.month,
                  x: Date.parse(row.month),
                  y: row.y,
                })),
              },
            ];
      const points = tracks
        .flatMap((track) => track.points)
        .filter(
          (point): point is Point & { y: number } =>
            point.y !== null && Number.isFinite(point.y),
        );
      if (!points.length || width < 80) {
        context.fillStyle = labelColor;
        context.font = "12px system-ui";
        context.fillText("유효한 값이 없습니다.", 15, height / 2);
        inspect.current = () => {};
        return;
      }
      const xs = points.map((point) => point.x);
      const ys = points.map((point) => point.y);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = isRolling ? -1 : Math.min(...ys);
      const maxY = isRolling ? 1 : Math.max(...ys);
      const xPadding = isScatter ? Math.max((maxX - minX) * 0.08, 0.1) : 0;
      const yPadding = isRolling ? 0 : Math.max((maxY - minY) * 0.12, 0.1);
      const left = 52;
      const right = width - 15;
      const top = 16;
      const bottom = height - 37;
      const positionX = (x: number) =>
        left +
        ((x - minX + xPadding) / (maxX - minX + 2 * xPadding || 1)) *
          (right - left);
      const positionY = (y: number) =>
        bottom -
        ((y - minY + yPadding) / (maxY - minY + 2 * yPadding || 1)) *
          (bottom - top);
      context.font = "11px system-ui";
      context.lineWidth = 1;
      for (let tick = 0; tick <= 4; tick++) {
        const value =
          minY - yPadding + ((maxY - minY + 2 * yPadding) * tick) / 4;
        const y = bottom - ((bottom - top) * tick) / 4;
        context.strokeStyle = grid;
        context.beginPath();
        context.moveTo(left, y);
        context.lineTo(right, y);
        context.stroke();
        context.fillStyle = labelColor;
        context.textAlign = "right";
        context.fillText(value.toFixed(2), left - 7, y + 4);
      }
      for (const track of tracks) {
        context.strokeStyle = track.color;
        context.fillStyle = track.color;
        context.lineWidth = 2;
        if (isScatter) {
          for (const point of track.points) {
            if (point.y === null) continue;
            context.beginPath();
            context.arc(
              positionX(point.x),
              positionY(point.y),
              3,
              0,
              Math.PI * 2,
            );
            context.fill();
          }
        } else {
          const segments = monthlySegments(
            track.points.map((point) => ({
              ...point,
              value: point.y,
            })),
          );
          for (const segment of segments) {
            context.beginPath();
            segment.forEach((point, index) => {
              const x = positionX(point.x);
              const y = positionY(point.value as number);
              if (index === 0) context.moveTo(x, y);
              else context.lineTo(x, y);
            });
            context.stroke();
            if (segment.length === 1) {
              const point = segment[0];
              context.beginPath();
              context.arc(
                positionX(point.x),
                positionY(point.value as number),
                3,
                0,
                Math.PI * 2,
              );
              context.fill();
            }
          }
        }
      }
      const highlighted = points.filter(
        (point) => point.month === selectedMonth,
      );
      if (highlighted.length) {
        const selected = highlighted[0];
        const markerX = positionX(selected.x);
        context.save();
        context.strokeStyle = labelColor;
        context.lineWidth = 1;
        context.setLineDash([4, 4]);
        context.beginPath();
        context.moveTo(markerX, top);
        context.lineTo(markerX, bottom);
        if (isScatter) {
          const markerY = positionY(selected.y);
          context.moveTo(left, markerY);
          context.lineTo(right, markerY);
        }
        context.stroke();
        context.setLineDash([]);
        for (const track of tracks) {
          const point = track.points.find(
            (point) => point.month === selectedMonth,
          );
          if (point?.y === null || point?.y === undefined) continue;
          context.beginPath();
          context.arc(
            positionX(point.x),
            positionY(point.y),
            5,
            0,
            Math.PI * 2,
          );
          context.fillStyle = styles.backgroundColor;
          context.fill();
          context.strokeStyle = track.color;
          context.lineWidth = 2;
          context.stroke();
        }
        const monthLabel = selected.month.slice(0, 7);
        const textWidth = context.measureText(monthLabel).width + 16;
        const labelX = Math.max(
          left,
          Math.min(markerX - textWidth / 2, right - textWidth),
        );
        context.fillStyle = styles.backgroundColor;
        context.fillRect(labelX, top, textWidth, 23);
        context.strokeStyle = grid;
        context.lineWidth = 1;
        context.strokeRect(labelX, top, textWidth, 23);
        context.fillStyle = labelColor;
        context.textAlign = "left";
        context.fillText(monthLabel, labelX + 8, top + 16);
        context.restore();
      }
      context.fillStyle = labelColor;
      context.textAlign = "left";
      context.fillText(
        isScatter ? minX.toFixed(2) : new Date(minX).toISOString().slice(0, 7),
        left,
        height - 13,
      );
      context.textAlign = "right";
      context.fillText(
        isScatter ? maxX.toFixed(2) : new Date(maxX).toISOString().slice(0, 7),
        right,
        height - 13,
      );
      inspect.current = (clientX, clientY) => {
        const rectangle = element.getBoundingClientRect();
        const mouseX = clientX - rectangle.left;
        const mouseY = clientY - rectangle.top;
        const nearest = points.reduce((best, point) => {
          const distance =
            Math.abs(positionX(point.x) - mouseX) +
            (isScatter ? Math.abs(positionY(point.y) - mouseY) : 0);
          const previous =
            Math.abs(positionX(best.x) - mouseX) +
            (isScatter ? Math.abs(positionY(best.y) - mouseY) : 0);
          return distance < previous ? point : best;
        });
        setSelectedMonth(nearest.month);
        if (isRolling) {
          const row = analysis.rolling.find(
            (row) => row.month === nearest.month,
          );
          if (row)
            setReadout(
              nearest.month.slice(0, 7) +
                " · Pearson " +
                coefficient(row.pearson) +
                " · Spearman " +
                coefficient(row.spearman) +
                " · " +
                row.n +
                "쌍",
            );
        } else {
          const row = analysis.pairs.find((row) => row.month === nearest.month);
          if (row)
            setReadout(
              nearest.month.slice(0, 7) +
                " · X " +
                row.x +
                " · Y " +
                row.y +
                " " +
                unit,
            );
        }
      };
    }

    const observer = new ResizeObserver(draw);
    observer.observe(container);
    draw();
    return () => observer.disconnect();
  }, [analysis, isRolling, isScatter, selectedMonth, unit, xLabel, yLabel]);

  return (
    <div className="lab-plot" ref={box}>
      <div className="lab-plot-title">
        <h3>{title}</h3>
        <span>{isRolling ? "상관계수 · −1~1" : unit}</span>
      </div>
      {!isScatter && (
        <div className="lab-legend">
          <span>
            <i className="lab-swatch primary" />
            {firstLabel}
          </span>
          <span>
            <i className="lab-swatch secondary" />
            {secondLabel}
          </span>
        </div>
      )}
      {isScatter && (
        <p className="lab-axis-label">
          가로 X · {xLabel} / 세로 Y · {yLabel}
        </p>
      )}
      <canvas
        ref={canvas}
        role="img"
        aria-label={
          title + ". 정확한 값은 분석 관측값 표에서 확인할 수 있습니다."
        }
        onPointerMove={(event) => inspect.current(event.clientX, event.clientY)}
        onPointerDown={(event) => inspect.current(event.clientX, event.clientY)}
        onPointerCancel={() => {
          setReadout("");
          setSelectedMonth(null);
        }}
        onPointerLeave={(event) => {
          if (event.pointerType === "mouse") {
            setReadout("");
            setSelectedMonth(null);
          }
        }}
      />
      <p className="lab-readout">
        {readout || "차트를 터치하거나 포인터를 움직여 값을 확인하세요."}
      </p>
    </div>
  );
}
