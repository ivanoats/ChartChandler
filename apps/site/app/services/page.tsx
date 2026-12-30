import { Icon } from "../icons";
import { Copy } from "../copy";
export const metadata = {
  title: "Professional services",
  description:
    "Work with Seattle cartographer Ivan Storck on print maps, web maps, and repeatable GIS publishing workflows.",
};
const email = "ivan@ivanstorck.com";
const brief = `Hi Ivan,

I'd like to discuss a mapping project.

Who will use the map and what they need to find:
Area and approximate scale:
Print size, web format or both:
Available data and permissions:
Timeline and budget:`;
const offerings = [
  [
    "Print cartography",
    "A trail guide needs to work at arm’s length, on the paper you’ll actually use. Plan the sheet layout, choose a scale and check the labels on a proof before sending the final PDF to your printer.",
    "alpine",
  ],
  [
    "Interactive web maps",
    "Give readers a way to explore a neighborhood, follow a route or switch between layers. Design the map for small screens, keyboard controls and the connectivity your readers have in the field.",
    "town",
  ],
  [
    "GIS workflows and review",
    "If your team republishes a map every season, make the changes easier to check. Review sources and permissions, connect your GIS tools, and document how to reproduce and compare each edition.",
    "sound",
  ],
];
export default function Services() {
  return (
    <>
      <div className="mast services-mast">
        <div className="wrap">
          <h1>Professional services</h1>
          <p>
            Work with Ivan Storck, a Seattle cartographer and software
            architect, on a single map or a whole series.
          </p>
          <a className="btn primary" href="#contact">
            Discuss a project <Icon name="down" size={18} />
          </a>
        </div>
      </div>
      <section className="wrap offerings" aria-label="Services">
        {offerings.map(([title, description, art]) => (
          <div key={title}>
            <div
              className="swatch"
              style={{ backgroundImage: "url(/maps/" + art + ".webp)" }}
            />
            <div>
              <h2>{title}</h2>
              <p>{description}</p>
            </div>
          </div>
        ))}
      </section>
      <section className="learn" id="contact">
        <div className="wrap split">
          <div>
            <h2>What should your reader find?</h2>
            <p>
              Start with the question your map needs to answer. A rough idea of
              the area, format and deadline helps. Leave private data out of the
              first email.
            </p>
          </div>
          <div>
            <h3>
              <a href={"mailto:" + email}>{email}</a>
            </h3>
            <p>
              Open a short project brief in your email app. You can edit it
              before sending.
            </p>
            <div className="actions">
              <a
                className="btn primary"
                href={
                  "mailto:" +
                  email +
                  "?subject=ChartChandler%20project&body=" +
                  encodeURIComponent(brief)
                }
              >
                <Icon name="mail" />
                Draft an email
              </a>
              <Copy text={email} label="Copy email address" />
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
