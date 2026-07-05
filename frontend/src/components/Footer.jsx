export default function Footer() {
  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <span className="site-footer-brand">
          proxyforge
        </span>
        <span className="site-footer-sep">·</span>
        <span className="site-footer-tag">
          multi-tenant proxy infrastructure
        </span>
        <span className="site-footer-spacer" />
        <span className="site-footer-links">
          built by{" "}
          <a
            href="https://arphost.com"
            target="_blank"
            rel="noopener noreferrer"
            className="site-footer-link"
          >
            arphost.com
          </a>
          <span className="site-footer-sep">·</span>
          <a
            href="https://arphost.com/support"
            target="_blank"
            rel="noopener noreferrer"
            className="site-footer-link"
          >
            support
          </a>
          <span className="site-footer-sep">·</span>
          <a
            href="https://arphost.com/legal"
            target="_blank"
            rel="noopener noreferrer"
            className="site-footer-link"
          >
            legal
          </a>
        </span>
      </div>
    </footer>
  );
}
