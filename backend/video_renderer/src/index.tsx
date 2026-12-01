import React from "react";
import {Composition, registerRoot} from "remotion";
import {HindiExplainer, calculateVideoMetadata} from "./Video";

const Root: React.FC = () => (
  <Composition
    id="HindiExplainer"
    component={HindiExplainer}
    width={1920}
    height={1080}
    fps={30}
    durationInFrames={180}
    defaultProps={{fps: 30, scenes: [], subtitles: [], transitionFrames: 12}}
    calculateMetadata={calculateVideoMetadata}
  />
);

registerRoot(Root);
