import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error?.message || "页面渲染遇到异常" };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Opportunity Radar UI ErrorBoundary:", error, info.componentStack);
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }
    return (
      <div className="error-boundary-wrap">
        <div className="error-boundary-card">
          <div style={{ fontSize: 28, marginBottom: 6 }}>🛡️</div>
          <h2 style={{ margin: "0 0 8px", fontSize: 19 }}>页面未能显示</h2>
          <p className="muted" style={{ fontSize: 13.5, lineHeight: 1.6, margin: "0 0 14px" }}>
            请重新加载。如果问题持续出现，请记录下方错误信息。
          </p>
          {this.state.message && (
            <div className="code-snippet-box" style={{ marginBottom: 14, textAlign: "left" }}>
              {this.state.message}
            </div>
          )}
          <div style={{ display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn primary"
              onClick={() => window.location.reload()}
            >
              重新加载工作台
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                window.location.href = "/?modal=health";
              }}
            >
              直达数据与备份
            </button>
          </div>
        </div>
      </div>
    );
  }
}
