import React from "react";
import {
  AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";

type RenderScene = {
  sceneNumber: number;
  title: string;
  onScreenText: string[];
  visualDescription: string;
  audioSrc: string;
  durationInFrames: number;
};
type SubtitleCue = {startFrame: number; endFrame: number; text: string};
type VideoProps = {fps: number; scenes: RenderScene[]; subtitles: SubtitleCue[]; transitionFrames: number};

const backgrounds = ["#101B35", "#172B46", "#142B36", "#252044"];

export const calculateVideoMetadata = ({props}: {props: VideoProps}) => ({
  durationInFrames: props.scenes.reduce((sum, scene) => sum + scene.durationInFrames, 0),
  fps: props.fps || 30,
  width: 1920,
  height: 1080,
});

const SceneSlide: React.FC<{
  scene: RenderScene; index: number; subtitles: SubtitleCue[]; transitionFrames: number;
}> = ({scene, index, subtitles, transitionFrames}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const fade = Math.min(transitionFrames, Math.floor(durationInFrames / 3));
  const opacity = interpolate(
    frame, [0, fade, Math.max(fade, durationInFrames - fade), durationInFrames],
    [0, 1, 1, 0], {extrapolateLeft: "clamp", extrapolateRight: "clamp"},
  );
  const activeSubtitle = subtitles.find((cue) => frame >= cue.startFrame && frame < cue.endFrame);
  const visualItems = scene.onScreenText.length ? scene.onScreenText.slice(0, 3) : [scene.title];

  return (
    <AbsoluteFill style={{
      opacity,
      background: "radial-gradient(circle at 82% 18%, #315b78 0%, transparent 34%), " + backgrounds[index % backgrounds.length],
      color: "#F8FAFC", padding: "88px 112px 70px",
      fontFamily: "Noto Sans Devanagari, Noto Sans, Arial, sans-serif",
    }}>
      <div style={{display: "flex", justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontSize: 26, letterSpacing: 4, color: "#7DD3FC"}}>HINDI AI TEACHER</div>
        <div style={{fontSize: 24, color: "#CBD5E1"}}>SCENE {scene.sceneNumber}</div>
      </div>
      <div style={{fontSize: 62, fontWeight: 800, lineHeight: 1.15, marginTop: 70, maxWidth: 1500}}>
        {scene.title}
      </div>
      <div style={{display: "grid", gridTemplateColumns: "1.1fr 0.9fr", gap: 56, marginTop: 54}}>
        <div style={{display: "flex", flexDirection: "column", gap: 20}}>
          {scene.onScreenText.map((item, itemIndex) => (
            <div key={itemIndex} style={{
              display: "flex", alignItems: "center", gap: 22,
              background: "rgba(255,255,255,0.09)", border: "1px solid rgba(255,255,255,0.16)",
              borderRadius: 22, padding: "22px 28px", fontSize: 34, lineHeight: 1.35,
            }}>
              <span style={{color: "#7DD3FC", fontSize: 30, fontWeight: 800}}>{String(itemIndex + 1).padStart(2, "0")}</span>
              <span>{item}</span>
            </div>
          ))}
        </div>
        <div style={{
          borderRadius: 30, padding: 42, minHeight: 380,
          background: "linear-gradient(145deg, rgba(125,211,252,0.18), rgba(255,255,255,0.04))",
          border: "1px solid rgba(125,211,252,0.3)", display: "flex",
          flexDirection: "column", justifyContent: "center", gap: 28,
        }}>
          <div style={{fontSize: 26, color: "#7DD3FC", fontWeight: 700}}>VISUAL EXPLANATION</div>
          <div style={{display: "flex", justifyContent: "center", alignItems: "center", gap: 12}}>
            {visualItems.map((item, itemIndex) => (
              <React.Fragment key={itemIndex}>
                <div style={{
                  borderRadius: 18, padding: "20px 18px", minWidth: 130, maxWidth: 190,
                  textAlign: "center", background: "#E0F2FE", color: "#0F2940",
                  fontSize: 22, fontWeight: 700, lineHeight: 1.25,
                }}>{item}</div>
                {itemIndex < visualItems.length - 1 && <div style={{fontSize: 30, color: "#7DD3FC"}}>→</div>}
              </React.Fragment>
            ))}
          </div>
          <div style={{fontSize: 25, lineHeight: 1.4, color: "#E2E8F0", textAlign: "center"}}>
            {scene.visualDescription}
          </div>
        </div>
      </div>
      {activeSubtitle && (
        <div style={{
          position: "absolute", left: 160, right: 160, bottom: 50,
          textAlign: "center", padding: "18px 32px", borderRadius: 16,
          background: "rgba(0,0,0,0.78)", color: "#FFFFFF",
          fontSize: 34, fontWeight: 600, lineHeight: 1.35,
        }}>
          {activeSubtitle.text}
        </div>
      )}
      <div style={{position: "absolute", left: 112, bottom: 28, fontSize: 18, color: "#94A3B8"}}>
        Learn • Understand • Revise
      </div>
      <Audio src={staticFile(scene.audioSrc)} />
    </AbsoluteFill>
  );
};

export const HindiExplainer: React.FC<VideoProps> = ({scenes, subtitles, transitionFrames}) => {
  let startFrame = 0;
  return (
    <AbsoluteFill style={{backgroundColor: "#0B1220"}}>
      {scenes.map((scene, index) => {
        const currentStart = startFrame;
        startFrame += scene.durationInFrames;
        const localCues = subtitles
          .filter((cue) => cue.startFrame >= currentStart && cue.startFrame < startFrame)
          .map((cue) => ({...cue, startFrame: cue.startFrame - currentStart, endFrame: cue.endFrame - currentStart}));
        return (
          <Sequence key={scene.sceneNumber} from={currentStart} durationInFrames={scene.durationInFrames}>
            <SceneSlide scene={scene} index={index} subtitles={localCues} transitionFrames={transitionFrames} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
