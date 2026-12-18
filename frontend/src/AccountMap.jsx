import React, { useEffect, useRef, useState } from "react";

// Keep the selected transfer in the middle and place nearby accounts around it.
function positions(nodes, width, height) {
  const others = nodes.slice(2);
  const points = new Map();
  const radius = width < 450 ? 0.165 : 0.13;
  points.set(nodes[0].id, [width * (.5 - radius), height * .49]);
  points.set(nodes[1].id, [width * (.5 + radius), height * .49]);
  others.forEach((node, i) => {
    const angle = (i + .5) * 2 * Math.PI / others.length - Math.PI / 2;
    points.set(node.id, [
      width / 2 + (width / 2 - 46) * Math.cos(angle),
      height / 2 - 6 + (height / 2 - 36) * Math.sin(angle),
    ]);
  });
  return points;
}

function drawConnections(canvas, edges, points, width, height, compact) {
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const focus = edges.find(edge => edge.selected);
  for (const edge of [...edges].reverse()) {
    if (!points.has(edge.source) || !points.has(edge.target)) continue;
    const [x, y] = points.get(edge.source);
    const [endX, endY] = points.get(edge.target);
    const distance = Math.hypot(endX - x, endY - y);
    const central = edge.target === focus.source || edge.target === focus.target;
    const gap = compact ? (central ? 15 : 8) : (central ? 21 : 14);
    const length = distance - gap;
    const reciprocal = edges.some(item => item.target === edge.source && item.source === edge.target);
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(Math.atan2(endY - y, endX - x));
    if (reciprocal) ctx.translate(0, 3);
    ctx.strokeStyle = ctx.fillStyle = edge.selected ? "#08766c" : "#99acba";
    ctx.lineWidth = edge.selected ? 2.4 : 1.2;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(length - 4, 0);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(length, 0);
    ctx.lineTo(length - 7, -3.4);
    ctx.lineTo(length - 7, 3.4);
    ctx.fill();
    ctx.restore();
  }
}

export default function AccountMap({ graph, compact = false, onSelect, selected }) {
  const container = useRef(null);
  const canvas = useRef(null);
  const [size, setSize] = useState([0, 0]);
  const [width, height] = size;
  const nodes = compact ? graph.nodes.slice(0, 6) : graph.nodes;
  const points = positions(nodes, width, height);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      setSize([entry.contentRect.width, entry.contentRect.height]);
    });
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    drawConnections(canvas.current, graph.edges, points, width, height, compact);
  }, [width, height, graph, compact]);

  return (
    <div ref={container} className={"account-map" + (compact ? " compact" : "")}>
      <canvas ref={canvas} aria-hidden="true" />
      {width > 0 && nodes.map(node => {
        const [left, top] = points.get(node.id);
        const Tag = onSelect ? "button" : "div";
        return (
          <Tag key={node.id} title={node.id} style={{ left, top }}
            className={"node " + node.role + (selected === node.id ? " focused" : "")}
            onClick={onSelect ? () => onSelect(node.id) : undefined}>
            <span>{node.id}</span>
          </Tag>
        );
      })}
      {compact && nodes.length < graph.nodes.length && <small>+{graph.nodes.length - nodes.length} more</small>}
    </div>
  );
}
