import { Comparison } from "./comparison";
import { Showcase } from "./viewer";
import { Icon } from "./icons";

export default function Home() {
  return (
    <>
      <Showcase />
      <section className="learn">
        <div className="wrap split">
          <div>
            <h2>One trail, two layouts.</h2>
            <p>
              Where does the trail leave the trees? A sketch club wants to find
              that spot on a photocopy of Juniper Wash. Switch between the two
              layouts ChartChandler proposed for their brief. The orange line
              follows the trail. The darker strip shows where the sheets
              overlap.
            </p>
            <a className="textlink" href="/docs/">
              Follow the quickstart <Icon name="arrow" size={17} />
            </a>
          </div>
          <Comparison />
        </div>
      </section>
      <section className="wrap split work">
        <h2>Professional services</h2>
        <div>
          <p>
            Work with Ivan Storck on a map for publication, an interactive web
            atlas, or a repeatable workflow for your GIS team.
          </p>
          <a href="/services/" className="btn primary">
            Explore services <Icon name="arrow" size={17} />
          </a>
        </div>
      </section>
    </>
  );
}
