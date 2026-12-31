import { Copy } from "../copy";
import { Icon } from "../icons";
export const metadata = {
  title: "Documentation",
  description:
    "Make a local map proposal for Juniper Wash, compare page scales, and learn how ChartChandler reviews print and web maps.",
};
const repo = "https://github.com/ivanoats/ChartChandler";
const setup = `git clone https://github.com/ivanoats/ChartChandler.git
cd ChartChandler
uv sync --project services/factory --frozen`;
const verify =
  "uv run --project services/factory --frozen python scripts/verify_setup.py";
const proposal = `mkdir -p runs
uv run --project services/factory --frozen chart-chandler propose examples/intake/workshop.json --html runs/proposal.html > /dev/null`;
const oneSheet = `sed 's/"page_budget": 2/"page_budget": 1/' examples/intake/workshop.json |
  uv run --project services/factory --frozen chart-chandler propose - --html runs/one-sheet.html > /dev/null`;
const web = `pnpm install --frozen-lockfile --ignore-scripts
pnpm typecheck
pnpm build
pnpm exec playwright install chromium`;
function Command({ text }: { text: string }) {
  return (
    <div className="command">
      <div>
        Terminal
        <Copy text={text} />
      </div>
      <pre>
        <code>{text}</code>
      </pre>
    </div>
  );
}
export default function Docs() {
  return (
    <>
      <div className="mast docs-mast">
        <div className="wrap">
          <h1>Documentation</h1>
          <p>
            Make your first map proposal with the sample field brief. You can
            run the exercise locally on Linux or macOS with Git and uv.
          </p>
        </div>
      </div>
      <div className="wrap handbook">
        <aside>
          <nav aria-label="On this page">
            <a href="#quickstart">Quickstart</a>
            <a href="#scale">Compare scales</a>
            <a href="#review">Review a draft</a>
            <a href="#render">Print and web</a>
            <a href="#checks">Quality checks</a>
            <a href={repo}>
              Source on GitHub <Icon name="external" size={16} />
            </a>
          </nav>
        </aside>
        <div className="guide">
          <section id="quickstart">
            <h2>Quickstart</h2>
            <p>
              A sketch club wants to find the spot where a trail leaves the
              trees near a stream. Some members carry a large-print photocopy.
              Others use a tablet without a network connection.
            </p>
            <p>
              Install{" "}
              <a href="https://docs.astral.sh/uv/getting-started/installation/">
                uv
              </a>{" "}
              0.12.5 or later so the first sync can download Python 3.12.14
              automatically if needed. Check your version with{" "}
              <code>uv --version</code>.
            </p>
            <Command text={setup} />
            <p>
              Check the setup from the repository root. After the first sync,
              this works offline.
            </p>
            <Command text={verify} />
            <p>
              Look for both Juniper Wash plans in the terminal. Two sheets fit
              at 1:30,000 and one sheet fits at 1:40,000. The check leaves no
              proposal files behind.
            </p>
            <p>
              To save a proposal you can open in a browser, use the{" "}
              <a href={repo + "/blob/main/examples/intake/workshop.json"}>
                workshop brief
              </a>
              . You can skip QGIS for this step.
            </p>
            <Command text={proposal} />
            <p>
              Open <code>runs/proposal.html</code> in a browser. Look for a
              two-sheet series at 1:30,000 for Juniper Wash, a fictional trail.
              The proposal explains the layout and lists the other scales it
              considered. The command won’t overwrite an existing HTML file.
              For another run, choose a new filename after <code>--html</code>.
            </p>
          </section>
          <section id="scale">
            <h2>Compare scales</h2>
            <p>
              Try a one-sheet budget on a copy of the brief. These commands
              keep the original example intact.
            </p>
            <Command text={oneSheet} />
            <p>
              Open <code>runs/one-sheet.html</code> and{" "}
              <code>runs/proposal.html</code> side by side.
            </p>
            <div className="comparison">
              <div>
                <strong>1:30,000</strong>Two sheets · 300 m per cm
              </div>
              <div>
                <strong>1:40,000</strong>One sheet · 400 m per cm
              </div>
            </div>
            <p>
              One sheet covers the whole trail, but the bend in the stream now
              takes up less space on paper. Which version would you carry to
              find the clearing?
            </p>
          </section>
          <section id="review">
            <h2>Review a draft</h2>
            <p>
              The proposal is a planning exercise. To make a map, a local
              operator registers a map specification, reviews its sources and
              exact contents, and approves each medium separately. The read-only
              Studio lets you inspect the draft.
            </p>
            <a className="textlink" href={repo + "#interview-draft-and-run"}>
              Follow the operator workflow <Icon name="arrow" size={17} />
            </a>
          </section>
          <section id="render">
            <h2>Print and web</h2>
            <p>
              For Studio and the offline web exporter, use Node.js 24.21.0 and
              pnpm 11.25.0. Run these commands at the repository root.
            </p>
            <Command text={web} />
            <p>
              Native print sheets use the separate{" "}
              <a href={repo + "/tree/main/adapters/qgis"}>QGIS adapter</a>.
              Check the{" "}
              <a href={repo + "/tree/main/tests/renderers/print"}>
                macOS prerequisites
              </a>{" "}
              for the exact application, fonts and projection files. The adapter
              uses GPLv3 only. The core uses Apache 2.0.
            </p>
          </section>
          <section id="checks">
            <h2>Quality checks</h2>
            <p>
              ChartChandler checks the rendered files for scale, geometry,
              legibility and label collisions. A reviewer still needs to answer
              the question in the brief. Can a reader find the clearing on both
              maps?
            </p>
            <p>
              Start with the{" "}
              <a href={repo + "/blob/main/docs/cartography.md"}>
                cartographic design guide
              </a>
              , then read the{" "}
              <a href={repo + "/blob/main/docs/quality.md"}>
                acceptance checks
              </a>{" "}
              and{" "}
              <a href={repo + "/blob/main/docs/human-review.md"}>
                human review protocol
              </a>
              .
            </p>
            <p>
              The toolkit is experimental. The examples use fictional places and
              are unsuitable for navigation.
            </p>
          </section>
        </div>
      </div>
    </>
  );
}
