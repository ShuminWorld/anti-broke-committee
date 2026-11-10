export type ReportRow = { section: string; label: string; value: string };
type ImagePage = { jpeg: Uint8Array; width: number; height: number };

export function buildPdf(pages: ImagePage[]): Uint8Array {
  if (!pages.length) throw new Error("No report pages");
  const encoder = new TextEncoder();
  const objects: Uint8Array[] = [];
  const bytes = (value: string) => encoder.encode(value);
  const join = (parts: Uint8Array[]) => {
    const merged = new Uint8Array(parts.reduce((size, part) => size + part.length, 0));
    let cursor = 0;
    for (const part of parts) { merged.set(part, cursor); cursor += part.length; }
    return merged;
  };
  objects.push(bytes("<< /Type /Catalog /Pages 2 0 R >>"));
  objects.push(bytes("<< /Type /Pages /Count " + pages.length + " /Kids [" +
    pages.map((_, index) => (3 + index * 3) + " 0 R").join(" ") + "] >>"));
  pages.forEach((page, index) => {
    const imageId = 4 + index * 3;
    const streamId = imageId + 1;
    objects.push(bytes("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] " +
      "/Resources << /XObject << /Im0 " + imageId + " 0 R >> >> /Contents " + streamId + " 0 R >>"));
    objects.push(join([
      bytes("<< /Type /XObject /Subtype /Image /Width " + page.width + " /Height " + page.height +
        " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + page.jpeg.length + " >>\nstream\n"),
      page.jpeg, bytes("\nendstream"),
    ]));
    const commands = "q 595.28 0 0 841.89 0 0 cm /Im0 Do Q\n";
    objects.push(bytes("<< /Length " + bytes(commands).length + " >>\nstream\n" + commands + "endstream"));
  });
  const parts = [bytes("%PDF-1.4\n")];
  const offsets = [0];
  let offset = parts[0].length;
  objects.forEach((object, index) => {
    offsets.push(offset);
    const part = join([bytes((index + 1) + " 0 obj\n"), object, bytes("\nendobj\n")]);
    parts.push(part);
    offset += part.length;
  });
  const entries = offsets.map((position, index) =>
    position.toString().padStart(10, "0") + (index === 0 ? " 65535 f \n" : " 00000 n \n")).join("");
  parts.push(bytes("xref\n0 " + offsets.length + "\n" + entries +
    "trailer\n<< /Size " + offsets.length + " /Root 1 0 R >>\nstartxref\n" + offset + "\n%%EOF\n"));
  return join(parts);
}

export function wrapText(text: string, maximumWidth: number, measure: (text: string) => number): string[] {
  const lines: string[] = [];
  for (const paragraph of text.split("\n")) {
    let line = "";
    for (const character of paragraph) {
      if (line && measure(line + character) > maximumWidth) {
        lines.push(line);
        line = "";
      }
      line += character;
    }
    lines.push(line);
  }
  return lines;
}

export async function renderReport(reportId: number, asOf: string, rows: ReportRow[]) {
  await document.fonts.ready;
  const width = 1240, height = 1754, margin = 72, lineHeight = 35;
  const pages: HTMLCanvasElement[] = [];
  let canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D, y: number;
  function newPage() {
    canvas = document.createElement("canvas");
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas unavailable");
    ctx = context;
    ctx.fillStyle = "#f4f0e7"; ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = "#302e2a"; ctx.font = '38px Georgia, "Noto Serif KR", serif';
    ctx.fillText("파산방지위원회 · 보고서 #" + reportId, margin, 90);
    ctx.font = '22px system-ui, "Noto Sans CJK KR", sans-serif';
    ctx.fillText(asOf + " · EXPERIMENTAL", margin, 132);
    ctx.strokeStyle = "#a6462d"; ctx.beginPath(); ctx.moveTo(margin, 155); ctx.lineTo(width - margin, 155); ctx.stroke();
    pages.push(canvas); y = 202;
  }
  newPage();
  let section = "";
  for (const row of rows) {
    const title = row.section !== section;
    if (title) {
      if (y! > height - 220) newPage();
      ctx!.font = 'bold 26px system-ui, "Noto Sans CJK KR", sans-serif'; ctx!.fillStyle = "#a6462d";
      ctx!.fillText(row.section, margin, y!); y! += 43; section = row.section;
    }
    ctx!.font = '24px system-ui, "Noto Sans CJK KR", sans-serif'; ctx!.fillStyle = "#302e2a";
    const lines = wrapText(row.label + "  " + row.value, width - margin * 2, text => ctx!.measureText(text).width);
    for (const line of lines) {
      if (y! > height - 110) {
        newPage();
        ctx!.font = '24px system-ui, "Noto Sans CJK KR", sans-serif';
      }
      ctx!.fillText(line, margin, y!); y! += lineHeight;
    }
    y! += 10;
  }
  const pngs: Blob[] = [], images: ImagePage[] = [];
  for (const [index, page] of pages.entries()) {
    const context = page.getContext("2d")!;
    context.fillStyle = "#6c665c"; context.font = "20px system-ui";
    context.fillText("ABC · 보고서 #" + reportId + " · " + (index + 1) + " / " + pages.length, margin, height - 48);
    pngs.push(await new Promise<Blob>((resolve, reject) =>
      page.toBlob(blob => blob ? resolve(blob) : reject(new Error("PNG export failed")), "image/png")));
    const encoded = atob(page.toDataURL("image/jpeg", 0.92).split(",")[1]);
    images.push({ jpeg: Uint8Array.from(encoded, c => c.charCodeAt(0)), width, height });
  }
  return { pngs, pdf: new Blob([buildPdf(images).buffer as ArrayBuffer], { type: "application/pdf" }) };
}
