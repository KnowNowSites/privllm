import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function MarkdownMessage({ content }: { content: string }) {
  return (
    <div style={{ lineHeight: 1.5, fontSize: 14 }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          code({ node, inline, className, children, ...props }: any) {
            const match = /language-(\w+)/.exec(className || "");
            return !inline && match ? (
              <div style={{ background: "#1e1e1e", color: "#d4d4d4", padding: 12, borderRadius: 6, overflowX: "auto", marginTop: 8, marginBottom: 8 }}>
                <pre style={{ margin: 0 }}>
                  <code className={className} {...props}>
                    {children}
                  </code>
                </pre>
              </div>
            ) : (
              <code style={{ background: "#f0f0f0", padding: "2px 4px", borderRadius: 4, fontSize: "0.9em" }} className={className} {...props}>
                {children}
              </code>
            );
          },
          p({ children }) {
            return <p style={{ marginTop: 0, marginBottom: 8 }}>{children}</p>;
          },
          ul({ children }) {
            return <ul style={{ paddingLeft: 20, marginTop: 0, marginBottom: 8 }}>{children}</ul>;
          },
          ol({ children }) {
            return <ol style={{ paddingLeft: 20, marginTop: 0, marginBottom: 8 }}>{children}</ol>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}