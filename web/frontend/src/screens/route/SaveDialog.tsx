import { useEffect, useState } from "react";
import { send } from "../../session/connect";
import { setState, useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Field } from "../../ui/blocks";
import { Sheet } from "../../ui/Sheet";
import { t } from "../../i18n";

/**
 * 旅程存档对话框 —— saves.py:save()：save_prompt 帧的 name 是后端算好的默认名
 * （session.py:245-252 的 current_name，例如「第 1 层 · 序章」），提交 save_slot 写入分档。
 * 名字留空时后端同样回落到 current_name（saves.py:13），所以这里原样提交输入。
 */
export function SaveDialog() {
  const prompt = useSession().savePrompt;
  const [name, setName] = useState(prompt?.name ?? "");

  // 外壳的焦点陷阱只服务面板（App 的 active），这个对话框自己把焦点送进输入框。
  useEffect(() => {
    document.querySelector<HTMLInputElement>(".save .block-field__control")?.focus();
  }, []);

  if (!prompt) return null;
  const close = () => setState({ savePrompt: null });
  const submit = () => {
    send({ action: "save_slot", name });
    close();
  };

  return (
    <Sheet onClose={close} label={t("route.save.title")}>
      <form className="save" onSubmit={(event) => { event.preventDefault(); submit(); }}>
        <h2 className="save__title">{t("route.save.title")}</h2>
        <Field
          label={t("route.save.nameLabel")}
          hint={t("route.save.hintPrefix") + prompt.name + t("route.save.hintSuffix")}
          value={name}
          onChange={setName}
        />
        <p className="save__note">{t("route.save.note")}</p>
        <div className="save__actions">
          <Button type="button" onClick={close}>{t("route.save.cancel")}</Button>
          <Button type="submit" variant="primary">{t("route.save.confirm")}</Button>
        </div>
      </form>
    </Sheet>
  );
}
