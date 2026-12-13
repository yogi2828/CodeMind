import React, { useMemo, useRef, useState } from "react";
import {
  Check,
  Code2,
  Copy,
  Download,
  Eye,
  FileDown,
  Maximize2,
  Minimize2,
  Network,
  RotateCcw,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { RepoFlowNode, RepositoryFlow } from "@/lib/types";

interface RepositoryFlowDiagramProps {
  flow: RepositoryFlow;
  onInspectFile?: (path: string) => void;
  onGenerateAi?: () => void;
  isGeneratingAi?: boolean;
  aiError?: string | null;
}

const LAYER_ORDER = ["manifests", "entrypoints", "ui", "api", "core", "data", "tests"];

interface PositionedNode extends RepoFlowNode {
  x: number;
  y: number;
  w: number;
  h: number;
  resolvedShape: "triangle" | "diamond" | "rect" | "cylinder" | "hexagon";
}

interface PaletteSpec {
  gradStart: string;
  gradEnd: string;
  stroke: string;
  accent: string;
  tagBg: string;
  tagText: string;
  defaultShape: "triangle" | "diamond" | "rect" | "cylinder" | "hexagon";
  badge: string;
}

const PALETTE: Record<string, PaletteSpec> = {
  manifests: {
    gradStart: "#2b1908",
    gradEnd: "#170e05",
    stroke: "#f59e0b",
    accent: "#fbbf24",
    tagBg: "rgba(245, 158, 11, 0.16)",
    tagText: "#fcd34d",
    defaultShape: "triangle",
    badge: "CONFIG",
  },
  entrypoints: {
    gradStart: "#062e24",
    gradEnd: "#041c16",
    stroke: "#10b981",
    accent: "#34d399",
    tagBg: "rgba(16, 185, 129, 0.16)",
    tagText: "#6ee7b7",
    defaultShape: "diamond",
    badge: "ENTRY",
  },
  ui: {
    gradStart: "#0b2942",
    gradEnd: "#081b2e",
    stroke: "#38bdf8",
    accent: "#7dd3fc",
    tagBg: "rgba(56, 189, 248, 0.16)",
    tagText: "#bae6fd",
    defaultShape: "rect",
    badge: "UI VIEW",
  },
  api: {
    gradStart: "#1e1b4b",
    gradEnd: "#131133",
    stroke: "#818cf8",
    accent: "#a5b4fc",
    tagBg: "rgba(129, 140, 248, 0.18)",
    tagText: "#c7d2fe",
    defaultShape: "rect",
    badge: "API ROUTE",
  },
  core: {
    gradStart: "#24144a",
    gradEnd: "#150c2e",
    stroke: "#a78bfa",
    accent: "#c4b5fd",
    tagBg: "rgba(167, 139, 250, 0.18)",
    tagText: "#ddd6fe",
    defaultShape: "rect",
    badge: "CORE ENGINE",
  },
  data: {
    gradStart: "#0c2d3a",
    gradEnd: "#071c26",
    stroke: "#22d3ee",
    accent: "#67e8f9",
    tagBg: "rgba(34, 211, 238, 0.16)",
    tagText: "#a5f3fc",
    defaultShape: "cylinder",
    badge: "DATA / I/O",
  },
  tests: {
    gradStart: "#112233",
    gradEnd: "#0a1521",
    stroke: "#2dd4bf",
    accent: "#5eead4",
    tagBg: "rgba(45, 212, 191, 0.15)",
    tagText: "#99f6e4",
    defaultShape: "hexagon",
    badge: "QA GATE",
  },
};

function truncate(str: string, max: number): string {
  return str.length > max ? str.slice(0, max - 1) + "…" : str;
}

function renderDesignerNode(
  node: PositionedNode,
  isSelected: boolean,
  isHovered: boolean,
  isDimmed: boolean
) {
  const pal = PALETTE[node.layer] || PALETTE.core;
  const shape = node.resolvedShape;
  const { x, y, w, h } = node;
  const cx = x + w / 2;
  const cy = y + h / 2;
  const opacity = isDimmed ? 0.28 : 1;
  const stroke = isSelected ? "#ffffff" : isHovered ? pal.accent : pal.stroke;
  const strokeWidth = isSelected ? 2.4 : isHovered ? 2 : 1.4;
  const gradUrl = `url(#cm-grad-${node.layer in PALETTE ? node.layer : "core"})`;
  const titleText = truncate(node.title || node.label, 23);
  const subText = truncate(node.path, 28);
  const fileCount = (node.files?.length || 1);
  const metaChip = `${pal.badge} • ${node.symbol_count} sym${fileCount > 1 ? ` • ${fileCount} files` : ""}`;

  if (shape === "triangle") {
    // Wide architectural pyramid with safe lower text tray so labels never hit diagonals
    const pts = `${cx},${y + 2} ${x + w - 4},${y + h - 2} ${x + 4},${y + h - 2}`;
    return (
      <g opacity={opacity} filter={isSelected ? "url(#cm-glow)" : "url(#cm-shadow)"}>
        <polygon points={pts} fill={gradUrl} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
        <rect
          x={cx - 32}
          y={y + 22}
          width={64}
          height={15}
          rx={7.5}
          fill={pal.tagBg}
          stroke={pal.stroke}
          strokeOpacity={0.5}
          strokeWidth={0.8}
        />
        <text
          x={cx}
          y={y + 32.5}
          textAnchor="middle"
          fill={pal.tagText}
          fontSize="8.5"
          fontWeight="700"
          letterSpacing="0.06em"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {pal.badge}
        </text>
        <rect
          x={x + 22}
          y={y + 44}
          width={w - 44}
          height={42}
          rx={8}
          fill="rgba(2, 6, 23, 0.72)"
          stroke={pal.stroke}
          strokeOpacity={0.35}
          strokeWidth={0.8}
        />
        <text
          x={cx}
          y={y + 62}
          textAnchor="middle"
          fill="#f8fafc"
          fontSize="11.5"
          fontWeight="700"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {truncate(titleText, 20)}
        </text>
        <text
          x={cx}
          y={y + 78}
          textAnchor="middle"
          fill="#cbd5e1"
          fontSize="9.5"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {truncate(node.label, 22)}
        </text>
      </g>
    );
  }

  if (shape === "diamond") {
    // Precision diamond gateway with frosted center label pill across the wide equator
    const pts = `${cx},${y + 2} ${x + w - 2},${cy} ${cx},${y + h - 2} ${x + 2},${cy}`;
    return (
      <g opacity={opacity} filter={isSelected ? "url(#cm-glow)" : "url(#cm-shadow)"}>
        <polygon points={pts} fill={gradUrl} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
        <rect
          x={x + 22}
          y={cy - 22}
          width={w - 44}
          height={44}
          rx={9}
          fill="rgba(2, 6, 23, 0.82)"
          stroke={pal.stroke}
          strokeOpacity={0.45}
          strokeWidth={0.9}
        />
        <text
          x={cx}
          y={cy - 6}
          textAnchor="middle"
          fill={pal.tagText}
          fontSize="8"
          fontWeight="700"
          letterSpacing="0.08em"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {pal.badge} • {node.language.toUpperCase()}
        </text>
        <text
          x={cx}
          y={cy + 8}
          textAnchor="middle"
          fill="#f8fafc"
          fontSize="11.5"
          fontWeight="700"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {truncate(titleText, 20)}
        </text>
        <text
          x={cx}
          y={cy + 19}
          textAnchor="middle"
          fill="#94a3b8"
          fontSize="8.5"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {truncate(node.label, 22)}
        </text>
      </g>
    );
  }

  if (shape === "cylinder") {
    const rx = (w - 8) / 2;
    const ry = 10;
    const bx = x + 4;
    const bw = w - 8;
    const bodyPath = `M ${bx},${y + ry + 2} L ${bx},${y + h - ry - 2} A ${rx},${ry} 0 0 0 ${bx + bw},${y + h - ry - 2} L ${bx + bw},${y + ry + 2} Z`;
    return (
      <g opacity={opacity} filter={isSelected ? "url(#cm-glow)" : "url(#cm-shadow)"}>
        <path d={bodyPath} fill={gradUrl} stroke={stroke} strokeWidth={strokeWidth} />
        <ellipse cx={cx} cy={y + ry + 2} rx={rx} ry={ry} fill={pal.gradStart} stroke={stroke} strokeWidth={strokeWidth} />
        <ellipse cx={cx} cy={y + ry + 2} rx={rx - 14} ry={ry - 4} fill="none" stroke={pal.accent} strokeOpacity={0.28} strokeWidth={1} />
        <rect x={cx - 34} y={y + 24} width={68} height={14} rx={7} fill={pal.tagBg} />
        <text
          x={cx}
          y={y + 34}
          textAnchor="middle"
          fill={pal.tagText}
          fontSize="8"
          fontWeight="700"
          letterSpacing="0.06em"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {pal.badge}
        </text>
        <text
          x={cx}
          y={y + 54}
          textAnchor="middle"
          fill="#f8fafc"
          fontSize="11.5"
          fontWeight="700"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {titleText}
        </text>
        <text
          x={cx}
          y={y + 71}
          textAnchor="middle"
          fill="#94a3b8"
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {truncate(subText, 24)}
        </text>
      </g>
    );
  }

  if (shape === "hexagon") {
    const pad = 20;
    const pts = `${x + pad},${y + 2} ${x + w - pad},${y + 2} ${x + w - 2},${cy} ${x + w - pad},${y + h - 2} ${x + pad},${y + h - 2} ${x + 2},${cy}`;
    return (
      <g opacity={opacity} filter={isSelected ? "url(#cm-glow)" : "url(#cm-shadow)"}>
        <polygon points={pts} fill={gradUrl} stroke={stroke} strokeWidth={strokeWidth} strokeLinejoin="round" />
        <rect x={cx - 36} y={y + 13} width={72} height={15} rx={7.5} fill={pal.tagBg} />
        <text
          x={cx}
          y={y + 23.5}
          textAnchor="middle"
          fill={pal.tagText}
          fontSize="8"
          fontWeight="700"
          letterSpacing="0.06em"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {pal.badge}
        </text>
        <text
          x={cx}
          y={y + 47}
          textAnchor="middle"
          fill="#f8fafc"
          fontSize="11.5"
          fontWeight="700"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {truncate(titleText, 21)}
        </text>
        <text
          x={cx}
          y={y + 64}
          textAnchor="middle"
          fill="#94a3b8"
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {truncate(subText, 22)}
        </text>
        <text
          x={cx}
          y={y + 79}
          textAnchor="middle"
          fill={pal.accent}
          fontSize="8.5"
          fontFamily="Inter, system-ui, sans-serif"
          opacity={0.9}
        >
          {node.symbol_count} symbols
        </text>
      </g>
    );
  }

  // Sleek Studio Rounded Card with left semantic rail
  return (
    <g opacity={opacity} filter={isSelected ? "url(#cm-glow)" : "url(#cm-shadow)"}>
      <rect x={x + 2} y={y + 2} width={w - 4} height={h - 4} rx={14} fill={gradUrl} stroke={stroke} strokeWidth={strokeWidth} />
      <rect x={x + 8} y={y + 14} width={4} height={h - 28} rx={2} fill={pal.accent} />
      <rect x={x + 20} y={y + 12} width={Math.min(168, metaChip.length * 5.8 + 14)} height={16} rx={6} fill={pal.tagBg} />
      <text
        x={x + 27}
        y={y + 23}
        fill={pal.tagText}
        fontSize="8"
        fontWeight="700"
        letterSpacing="0.05em"
        fontFamily="Inter, system-ui, sans-serif"
      >
        {metaChip}
      </text>
      <text
        x={x + 20}
        y={y + 47}
        fill="#f8fafc"
        fontSize="12"
        fontWeight="700"
        fontFamily="Inter, system-ui, sans-serif"
      >
        {titleText}
      </text>
      <text
        x={x + 20}
        y={y + 64}
        fill="#94a3b8"
        fontSize="9.2"
        fontFamily="JetBrains Mono, ui-monospace, monospace"
      >
        {subText}
      </text>
      {node.description ? (
        <text
          x={x + 20}
          y={y + 80}
          fill="#64748b"
          fontSize="8.8"
          fontFamily="Inter, system-ui, sans-serif"
        >
          {truncate(node.description, 33)}
        </text>
      ) : null}
    </g>
  );
}

export const RepositoryFlowDiagram: React.FC<RepositoryFlowDiagramProps> = ({
  flow,
  onInspectFile,
  onGenerateAi,
  isGeneratingAi = false,
  aiError = null,
}) => {
  const [viewMode, setViewMode] = useState<"diagram" | "mermaid">("diagram");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [fitMode, setFitMode] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [fullscreen, setFullscreen] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const stageBuckets = useMemo(() => {
    // Group either by explicit AI stage indices or deterministic layer order
    if (flow.stages && flow.stages.length > 0) {
      return flow.stages
        .map((st) => ({
          key: st.key,
          title: st.title,
          subtitle: st.subtitle || "",
          nodes: flow.nodes.filter((n) => (n.stage ?? 0) === st.index),
        }))
        .filter((b) => b.nodes.length > 0);
    }

    const map = new Map<string, RepoFlowNode[]>();
    for (const key of LAYER_ORDER) map.set(key, []);
    for (const node of flow.nodes) {
      const bucket = map.get(node.layer) ?? [];
      bucket.push(node);
      map.set(node.layer, bucket);
    }
    return Array.from(map.entries())
      .filter(([, list]) => list.length > 0)
      .map(([key, list], idx) => ({
        key,
        title: flow.layers[key] || key,
        subtitle: `Stage ${idx + 1}`,
        nodes: list,
      }));
  }, [flow.stages, flow.nodes, flow.layers]);

  const layout = useMemo(() => {
    const colWidth = 248;
    const colGap = 78;
    const nodeW = 224;
    const nodeH = 96;
    const rowGap = 34;
    const padX = 36;
    const padY = 82;

    const positioned: PositionedNode[] = [];
    const byId = new Map<string, PositionedNode>();
    const colMeta: Array<{ key: string; title: string; subtitle: string; x: number; w: number; count: number }> = [];
    let maxRows = 1;

    stageBuckets.forEach((bucket, colIdx) => {
      const slice = bucket.nodes.slice(0, 7);
      maxRows = Math.max(maxRows, slice.length);
      const colX = padX + colIdx * (colWidth + colGap);
      colMeta.push({
        key: bucket.key,
        title: bucket.title,
        subtitle: bucket.subtitle,
        x: colX,
        w: colWidth,
        count: bucket.nodes.length,
      });

      slice.forEach((n, rowIdx) => {
        const pal = PALETTE[n.layer] || PALETTE.core;
        const resolvedShape = n.shape || pal.defaultShape;
        const pn: PositionedNode = {
          ...n,
          x: colX + (colWidth - nodeW) / 2,
          y: padY + rowIdx * (nodeH + rowGap),
          w: nodeW,
          h: nodeH,
          resolvedShape,
        };
        positioned.push(pn);
        byId.set(n.id, pn);
      });
    });

    const width = Math.max(
      760,
      padX * 2 + stageBuckets.length * colWidth + Math.max(0, stageBuckets.length - 1) * colGap
    );
    const height = Math.max(360, padY + maxRows * (nodeH + rowGap) + 46);
    return { positioned, byId, colMeta, width, height, padY };
  }, [stageBuckets]);

  const activeFocusId = hoveredId ?? selectedId;
  const selectedNode = flow.nodes.find((n) => n.id === selectedId) ?? flow.nodes[0] ?? null;
  const incomingEdges = flow.edges.filter((e) => e.target === selectedNode?.id);
  const outgoingEdges = flow.edges.filter((e) => e.source === selectedNode?.id);
  const focusIncoming = flow.edges.filter((e) => e.target === activeFocusId);
  const focusOutgoing = flow.edges.filter((e) => e.source === activeFocusId);
  const relatedIds = new Set([
    ...(activeFocusId ? [activeFocusId] : []),
    ...focusIncoming.map((e) => e.source),
    ...focusOutgoing.map((e) => e.target),
  ]);

  const handleCopyMermaid = async () => {
    try {
      await navigator.clipboard.writeText(flow.mermaid_diagram);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleDownloadMermaid = () => {
    const blob = new Blob([flow.mermaid_diagram], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${flow.full_name.replace("/", "-")}-flow.mmd`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadSvg = () => {
    if (!svgRef.current) return;
    const serializer = new XMLSerializer();
    const svgStr = serializer.serializeToString(svgRef.current);
    const blob = new Blob([svgStr], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${flow.full_name.replace("/", "-")}-architecture.svg`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadPdf = async () => {
    if (!svgRef.current) return;
    setExportingPdf(true);
    try {
      const { jsPDF } = await import("jspdf");
      const serializer = new XMLSerializer();
      const svgText = serializer.serializeToString(svgRef.current);
      const svgBlob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
      const svgUrl = URL.createObjectURL(svgBlob);

      const img = new Image();
      await new Promise<void>((resolve, reject) => {
        img.onload = () => resolve();
        img.onerror = () => reject(new Error("SVG render failed"));
        img.src = svgUrl;
      });

      const scale = 3;
      const canvas = document.createElement("canvas");
      canvas.width = layout.width * scale;
      canvas.height = layout.height * scale;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.fillStyle = "#030712";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      }
      URL.revokeObjectURL(svgUrl);

      const pngData = canvas.toDataURL("image/png");
      const pdf = new jsPDF({ orientation: "landscape", unit: "pt", format: "a4" });
      const pageW = pdf.internal.pageSize.getWidth();
      const pageH = pdf.internal.pageSize.getHeight();

      pdf.setFillColor(15, 23, 42);
      pdf.rect(0, 0, pageW, 68, "F");
      pdf.setTextColor(248, 250, 252);
      pdf.setFontSize(15);
      pdf.text(flow.title || `CodeMind Architecture Flow — ${flow.full_name}`, 28, 26);
      pdf.setFontSize(9);
      pdf.setTextColor(148, 163, 184);
      const modeBadge =
        flow.generation_mode === "ai_synthesized"
          ? `AI Synthesized (${flow.ai_model || flow.ai_provider || "LLM"})`
          : "Static AST & Import Analysis";
      pdf.text(
        `${flow.full_name} • Commit ${flow.commit_sha.slice(0, 10)} • ${modeBadge} • ${flow.node_count} Components • ${flow.edge_count} Flows`,
        28,
        42
      );
      if (flow.summary) {
        pdf.setTextColor(203, 213, 225);
        pdf.text(truncate(flow.summary, 130), 28, 57);
      }

      const availW = pageW - 56;
      const availH = pageH - 122;
      const ratio = Math.min(availW / layout.width, availH / layout.height);
      const drawW = layout.width * ratio;
      const drawH = layout.height * ratio;
      const offsetX = 28 + (availW - drawW) / 2;
      pdf.addImage(pngData, "PNG", offsetX, 82, drawW, drawH);

      pdf.setFontSize(8);
      pdf.setTextColor(100, 116, 139);
      pdf.text(
        "Shapes: Triangle = Manifests/Config | Diamond = Entry Points | Card = UI/API/Core | Cylinder = Data/I/O | Hexagon = QA Tests   •   CodeMind (Developed by Yogendra Karri)",
        28,
        pageH - 18
      );
      pdf.save(`${flow.full_name.replace("/", "-")}-architecture.pdf`);
    } finally {
      setExportingPdf(false);
    }
  };

  // Precompute fan-out port offsets so parallel arrows never stack directly atop each other
  const edgeGeometry = useMemo(() => {
    const outGroups = new Map<string, number>();
    const inGroups = new Map<string, number>();
    return flow.edges
      .map((edge, idx) => {
        const src = layout.byId.get(edge.source);
        const dst = layout.byId.get(edge.target);
        if (!src || !dst) return null;

        const outIdx = outGroups.get(edge.source) ?? 0;
        outGroups.set(edge.source, outIdx + 1);
        const inIdx = inGroups.get(edge.target) ?? 0;
        inGroups.set(edge.target, inIdx + 1);

        const totalOut = flow.edges.filter((e) => e.source === edge.source).length;
        const totalIn = flow.edges.filter((e) => e.target === edge.target).length;
        const srcOff = (outIdx - (totalOut - 1) / 2) * 14;
        const dstOff = (inIdx - (totalIn - 1) / 2) * 14;

        const forward = src.x + 10 < dst.x;
        let pathD: string;
        let labelX: number;
        let labelY: number;

        if (forward) {
          const x1 = src.x + src.w - 2;
          const y1 = src.y + src.h / 2 + srcOff;
          const x2 = dst.x + 2;
          const y2 = dst.y + dst.h / 2 + dstOff;
          const dx = Math.max(44, Math.abs(x2 - x1) * 0.45);
          pathD = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
          labelX = (x1 + x2) / 2;
          labelY = (y1 + y2) / 2 - 2;
        } else if (Math.abs(src.x - dst.x) < 12) {
          // Same-column vertical edge routed smoothly along right gutter
          const topNode = src.y < dst.y ? src : dst;
          const xStart = src.x + src.w - 6;
          const yStart = src.y + src.h / 2;
          const xEnd = dst.x + dst.w - 6;
          const yEnd = dst.y + dst.h / 2;
          const bow = 36 + (outIdx % 3) * 12;
          pathD = `M ${xStart} ${yStart} C ${xStart + bow} ${yStart}, ${xEnd + bow} ${yEnd}, ${xEnd} ${yEnd}`;
          labelX = topNode.x + topNode.w + bow * 0.72;
          labelY = (yStart + yEnd) / 2;
        } else {
          // Backward / verification arc detour cleanly below nodes
          const x1 = src.x + src.w / 2;
          const y1 = src.y + src.h - 2;
          const x2 = dst.x + dst.w / 2;
          const y2 = dst.y + dst.h - 2;
          const drop = Math.max(y1, y2) + 42 + (idx % 3) * 14;
          pathD = `M ${x1} ${y1} C ${x1} ${drop}, ${x2} ${drop}, ${x2} ${y2}`;
          labelX = (x1 + x2) / 2;
          labelY = drop - 10;
        }

        return { edge, idx, pathD, labelX, labelY };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);
  }, [flow.edges, layout.byId]);

  const isAi = flow.generation_mode === "ai_synthesized";

  return (
    <div className={fullscreen ? "fixed inset-0 z-50 flex flex-col bg-slate-950 p-5 overflow-auto" : "space-y-4"}>
      {/* Top Designer Control Bar */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/75 px-4 py-3.5 text-xs space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-white">
                <Network className="h-4 w-4 text-indigo-400" />
                {flow.title || "Integrated Repository Architecture Flow"}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  isAi
                    ? "border border-indigo-500/40 bg-indigo-500/15 text-indigo-200"
                    : "border border-slate-700 bg-slate-800 text-slate-300"
                }`}
              >
                <Sparkles className="h-3 w-3" />
                {isAi ? `AI (${flow.ai_model || flow.ai_provider || "LLM"})` : "Static AST Baseline"}
              </span>
              <span className="text-slate-400">
                {flow.node_count} components • {flow.edge_count} connections •{" "}
                <code className="text-slate-300">{flow.commit_sha.slice(0, 8)}</code>
              </span>
            </div>
            {flow.summary ? <p className="text-xs text-slate-400">{flow.summary}</p> : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onGenerateAi ? (
              <button
                type="button"
                onClick={onGenerateAi}
                disabled={isGeneratingAi}
                className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/50 bg-indigo-600/20 px-3 py-1.5 text-xs font-semibold text-indigo-200 hover:bg-indigo-600/35 disabled:opacity-50"
              >
                <Sparkles className={`h-3.5 w-3.5 ${isGeneratingAi ? "animate-spin" : ""}`} />
                {isGeneratingAi ? "Synthesizing with AI..." : "Generate Flow with AI"}
              </button>
            ) : null}
            <button
              type="button"
              onClick={handleDownloadPdf}
              disabled={exportingPdf || viewMode !== "diagram"}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <FileDown className="h-3.5 w-3.5" />
              {exportingPdf ? "Exporting PDF..." : "Download PDF"}
            </button>
            <button
              type="button"
              onClick={handleDownloadSvg}
              disabled={viewMode !== "diagram"}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" /> SVG
            </button>
            <button
              type="button"
              onClick={handleCopyMermaid}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy Mermaid"}
            </button>
            <button
              type="button"
              onClick={handleDownloadMermaid}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> .mmd
            </button>
            <div className="inline-flex rounded-lg border border-slate-700 bg-slate-950 p-0.5">
              <button
                type="button"
                onClick={() => setViewMode("diagram")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs ${
                  viewMode === "diagram" ? "bg-indigo-600 text-white" : "text-slate-400"
                }`}
              >
                <Network className="h-3.5 w-3.5" /> Visual Diagram
              </button>
              <button
                type="button"
                onClick={() => setViewMode("mermaid")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs ${
                  viewMode === "mermaid" ? "bg-indigo-600 text-white" : "text-slate-400"
                }`}
              >
                <Code2 className="h-3.5 w-3.5" /> Mermaid Source
              </button>
            </div>
          </div>
        </div>

        {aiError ? (
          <div className="rounded-lg border border-amber-800/70 bg-amber-950/35 px-3 py-2 text-[11px] text-amber-200">
            AI synthesis note: {aiError}
          </div>
        ) : null}
      </div>

      {viewMode === "mermaid" ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4">
          <pre className="max-h-[32rem] overflow-auto font-mono text-xs leading-6 text-indigo-300">
            {flow.mermaid_diagram}
          </pre>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Interactive Designer Vector Canvas */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-9 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
              <div className="flex flex-wrap items-center gap-3">
                <span className="inline-flex items-center gap-1 text-amber-300">▲ Triangle: Config</span>
                <span className="inline-flex items-center gap-1 text-emerald-300">◆ Diamond: Entry Point</span>
                <span className="inline-flex items-center gap-1 text-indigo-300">▭ Card: UI/API/Core</span>
                <span className="inline-flex items-center gap-1 text-cyan-300">⛁ Cylinder: Data/I/O</span>
                <span className="inline-flex items-center gap-1 text-teal-300">⬡ Hexagon: QA Tests</span>
              </div>
              <div className="inline-flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    setFitMode(true);
                    setZoom(1);
                  }}
                  className={`rounded border px-2 py-0.5 text-[11px] ${
                    fitMode
                      ? "border-indigo-500 bg-indigo-600/25 text-indigo-200"
                      : "border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  Fit Canvas
                </button>
                <button
                  type="button"
                  aria-label="Zoom out"
                  onClick={() => {
                    setFitMode(false);
                    setZoom((z) => Math.max(0.6, Number((z - 0.15).toFixed(2))));
                  }}
                  className="rounded border border-slate-700 bg-slate-950 p-1 text-slate-300 hover:bg-slate-800"
                >
                  <ZoomOut className="h-3.5 w-3.5" />
                </button>
                <span className="px-1 font-mono text-[11px]">
                  {fitMode ? "Fit" : `${Math.round(zoom * 100)}%`}
                </span>
                <button
                  type="button"
                  aria-label="Zoom in"
                  onClick={() => {
                    setFitMode(false);
                    setZoom((z) => Math.min(1.6, Number((z + 0.15).toFixed(2))));
                  }}
                  className="rounded border border-slate-700 bg-slate-950 p-1 text-slate-300 hover:bg-slate-800"
                >
                  <ZoomIn className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Reset focus"
                  onClick={() => {
                    setSelectedId(null);
                    setHoveredId(null);
                  }}
                  className="rounded border border-slate-700 bg-slate-950 p-1 text-slate-300 hover:bg-slate-800"
                  title="Clear node filter"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen diagram"}
                  onClick={() => setFullscreen((f) => !f)}
                  className="rounded border border-slate-700 bg-slate-950 p-1 text-slate-300 hover:bg-slate-800"
                >
                  {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
                </button>
              </div>
            </div>

            <div className="overflow-auto rounded-xl border border-slate-800 bg-[#030712] p-2">
              <svg
                ref={svgRef}
                xmlns="http://www.w3.org/2000/svg"
                width={fitMode ? undefined : layout.width * zoom}
                height={fitMode ? undefined : layout.height * zoom}
                className={fitMode ? "w-full h-auto min-w-[640px]" : "block"}
                viewBox={`0 0 ${layout.width} ${layout.height}`}
                preserveAspectRatio="xMidYMid meet"
                role="img"
                aria-label="Repository visual architecture diagram"
              >
                <defs>
                  {/* Blueprint dot grid background */}
                  <pattern id="cm-dot-grid" width="24" height="24" patternUnits="userSpaceOnUse">
                    <circle cx="2" cy="2" r="1" fill="#1e293b" opacity="0.65" />
                  </pattern>
                  <radialGradient id="cm-canvas-bg" cx="50%" cy="45%" r="70%">
                    <stop offset="0%" stopColor="#0f172a" />
                    <stop offset="100%" stopColor="#020617" />
                  </radialGradient>

                  {/* Soft drop shadow & selected glow */}
                  <filter id="cm-shadow" x="-12%" y="-12%" width="124%" height="128%">
                    <feDropShadow dx="0" dy="6" stdDeviation="6" floodColor="#000000" floodOpacity="0.55" />
                  </filter>
                  <filter id="cm-glow" x="-18%" y="-18%" width="136%" height="136%">
                    <feDropShadow dx="0" dy="0" stdDeviation="7" floodColor="#6366f1" floodOpacity="0.65" />
                  </filter>

                  {/* Semantic Linear Gradients */}
                  {Object.entries(PALETTE).map(([key, spec]) => (
                    <linearGradient key={key} id={`cm-grad-${key}`} x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor={spec.gradStart} />
                      <stop offset="100%" stopColor={spec.gradEnd} />
                    </linearGradient>
                  ))}

                  <marker id="cm-arrow-flow" markerWidth="9" markerHeight="9" refX="7.5" refY="3.5" orient="auto">
                    <polygon points="0 0, 9 3.5, 0 7" fill="#818cf8" />
                  </marker>
                  <marker id="cm-arrow-test" markerWidth="9" markerHeight="9" refX="7.5" refY="3.5" orient="auto">
                    <polygon points="0 0, 9 3.5, 0 7" fill="#2dd4bf" />
                  </marker>
                  <marker id="cm-arrow-data" markerWidth="9" markerHeight="9" refX="7.5" refY="3.5" orient="auto">
                    <polygon points="0 0, 9 3.5, 0 7" fill="#22d3ee" />
                  </marker>
                </defs>

                {/* Canvas Backdrop */}
                <rect x={0} y={0} width={layout.width} height={layout.height} fill="url(#cm-canvas-bg)" />
                <rect x={0} y={0} width={layout.width} height={layout.height} fill="url(#cm-dot-grid)" />

                {/* Stage Swimlanes & Column Headers */}
                {layout.colMeta.map((col, idx) => (
                  <g key={col.key}>
                    <rect
                      x={col.x}
                      y={16}
                      width={col.w}
                      height={layout.height - 32}
                      rx={18}
                      fill="#0f172a"
                      fillOpacity={0.38}
                      stroke="#1e293b"
                      strokeWidth={1.1}
                    />
                    {/* Top Swimlane Pill Header */}
                    <rect
                      x={col.x + 12}
                      y={26}
                      width={col.w - 24}
                      height={36}
                      rx={10}
                      fill="#0f172a"
                      stroke="#334155"
                      strokeWidth={1}
                    />
                    <circle cx={col.x + 30} cy={44} r={10} fill="#312e81" stroke="#6366f1" strokeWidth={1} />
                    <text
                      x={col.x + 30}
                      y={47.5}
                      textAnchor="middle"
                      fill="#e0e7ff"
                      fontSize="9.5"
                      fontWeight="700"
                      fontFamily="Inter, system-ui, sans-serif"
                    >
                      0{idx + 1}
                    </text>
                    <text
                      x={col.x + 46}
                      y={42}
                      fill="#f1f5f9"
                      fontSize="10"
                      fontWeight="700"
                      fontFamily="Inter, system-ui, sans-serif"
                    >
                      {truncate(col.title, 28)}
                    </text>
                    <text
                      x={col.x + 46}
                      y={54}
                      fill="#94a3b8"
                      fontSize="8.5"
                      fontFamily="Inter, system-ui, sans-serif"
                    >
                      {truncate(col.subtitle || `${col.count} nodes`, 30)}
                    </text>
                  </g>
                ))}

                {/* Directed Bezier Dependency Paths + Action Labels */}
                {edgeGeometry.map(({ edge, idx, pathD, labelX, labelY }) => {
                  const isActive =
                    !activeFocusId || edge.source === activeFocusId || edge.target === activeFocusId;
                  const strokeColor =
                    edge.kind === "tests"
                      ? "#2dd4bf"
                      : edge.kind === "data"
                      ? "#22d3ee"
                      : "#818cf8";
                  const marker =
                    edge.kind === "tests"
                      ? "url(#cm-arrow-test)"
                      : edge.kind === "data"
                      ? "url(#cm-arrow-data)"
                      : "url(#cm-arrow-flow)";
                  const edgeLabel = truncate(edge.label || edge.kind, 18);
                  const pillW = Math.max(46, edgeLabel.length * 5.6 + 14);
                  return (
                    <g key={idx} opacity={isActive ? 1 : 0.14}>
                      <path
                        d={pathD}
                        fill="none"
                        stroke={strokeColor}
                        strokeWidth={isActive ? 2.1 : 1.1}
                        strokeDasharray={edge.kind === "tests" ? "6 4" : undefined}
                        markerEnd={marker}
                      />
                      {edgeLabel ? (
                        <g>
                          <rect
                            x={labelX - pillW / 2}
                            y={labelY - 9}
                            width={pillW}
                            height={18}
                            rx={9}
                            fill="#020617"
                            stroke={strokeColor}
                            strokeOpacity={0.6}
                            strokeWidth={0.9}
                          />
                          <text
                            x={labelX}
                            y={labelY + 3}
                            textAnchor="middle"
                            fill="#e2e8f0"
                            fontSize="8.5"
                            fontWeight="600"
                            fontFamily="Inter, system-ui, sans-serif"
                          >
                            {edgeLabel}
                          </text>
                        </g>
                      ) : null}
                    </g>
                  );
                })}

                {/* Geometric Vector Nodes */}
                {layout.positioned.map((node) => {
                  const isSelected = node.id === selectedNode?.id;
                  const isHovered = node.id === hoveredId;
                  const isDimmed = Boolean(activeFocusId) && !relatedIds.has(node.id);
                  return (
                    <g
                      key={node.id}
                      onClick={() => setSelectedId((curr) => (curr === node.id ? null : node.id))}
                      onMouseEnter={() => setHoveredId(node.id)}
                      onMouseLeave={() => setHoveredId(null)}
                      style={{ cursor: "pointer" }}
                    >
                      {renderDesignerNode(node, isSelected, isHovered, isDimmed)}
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>

          {/* Right Studio Inspector Drawer */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 text-xs space-y-3.5 lg:col-span-3">
            <h3 className="font-semibold uppercase tracking-wider text-slate-400">Component Inspector</h3>
            {!selectedNode ? (
              <p className="text-slate-400">
                Click any shape in the diagram to inspect its responsibilities, mapped files, and edges.
              </p>
            ) : (
              <>
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-indigo-200">
                      {PALETTE[selectedNode.layer]?.badge || selectedNode.layer}
                    </span>
                    <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-300">
                      {selectedNode.shape || "rect"}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-white">{selectedNode.title || selectedNode.label}</p>
                  {selectedNode.description ? (
                    <p className="text-xs leading-5 text-slate-300">{selectedNode.description}</p>
                  ) : null}
                </div>

                <div>
                  <p className="font-semibold text-slate-300">
                    Mapped Files ({selectedNode.files?.length || 1})
                  </p>
                  <div className="mt-1.5 space-y-1">
                    {(selectedNode.files?.length ? selectedNode.files : [selectedNode.path]).map((fp) => (
                      <button
                        key={fp}
                        type="button"
                        onClick={() => onInspectFile?.(fp)}
                        className="flex w-full items-center justify-between rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-left font-mono text-[11px] text-indigo-300 hover:border-indigo-600/60 hover:bg-slate-900"
                      >
                        <span className="truncate">{fp}</span>
                        <Eye className="ml-1.5 h-3 w-3 shrink-0 text-slate-400" />
                      </button>
                    ))}
                  </div>
                </div>

                {selectedNode.symbols.length > 0 ? (
                  <div>
                    <p className="font-semibold text-slate-300">Key Symbols</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {selectedNode.symbols.map((s) => (
                        <span
                          key={s}
                          className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300"
                        >
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div>
                  <p className="font-semibold text-slate-300">Downstream Flows ({outgoingEdges.length})</p>
                  {outgoingEdges.length === 0 ? (
                    <p className="text-[11px] text-slate-500">Terminal stage or standalone node.</p>
                  ) : (
                    <ul className="mt-1 space-y-1 font-mono text-[11px] text-emerald-300">
                      {outgoingEdges.map((e, i) => (
                        <li key={i}>
                          → {e.target} {e.label ? `(${e.label})` : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <p className="font-semibold text-slate-300">Upstream Inputs ({incomingEdges.length})</p>
                  {incomingEdges.length === 0 ? (
                    <p className="text-[11px] text-slate-500">Entry / root stage.</p>
                  ) : (
                    <ul className="mt-1 space-y-1 font-mono text-[11px] text-indigo-300">
                      {incomingEdges.map((e, i) => (
                        <li key={i}>
                          ← {e.source} {e.label ? `(${e.label})` : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
