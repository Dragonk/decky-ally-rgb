import { definePlugin } from "@decky/api";
import { staticClasses } from "@decky/ui";
import { FaLightbulb } from "react-icons/fa";
import { getSteamLanguage } from "./api";
import { QuickPanel } from "./components/QuickPanel";
import { pickLang, setLang, useLang } from "./i18n";

function Content() {
  useLang();
  return <QuickPanel />;
}

export default definePlugin(() => {
  setLang(pickLang(navigator.language, undefined, "auto"));
  getSteamLanguage()
    .then((res) => setLang(pickLang(navigator.language, res.language, "auto")))
    .catch(() => undefined);

  return {
    name: "Decky Ally RGB",
    titleView: <div className={staticClasses.Title}>Decky Ally RGB</div>,
    content: <Content />,
    icon: <FaLightbulb />,
    onDismount() {},
  };
});
