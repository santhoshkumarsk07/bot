export default function LoadingScreen({ caption = "loading…" }) {
  return (
    <div className="loading-screen">
      <div style={{ textAlign: "center" }}>
        <div className="loading-logo">A</div>
        <div className="loading-cap">{caption}</div>
      </div>
    </div>
  );
}
