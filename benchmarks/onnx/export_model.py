"""Export Beat This! small0 from its official checkpoint for ONNX Runtime."""

import argparse
import base64
from types import MethodType

import numpy as np
import onnx
import onnxruntime as ort
import torch
from beat_this.inference import Audio2Beats
from beat_this.model.roformer import Attention


class Fused(torch.autograd.Function):
    @staticmethod
    def forward(ctx, q, k, v, heads):
        def split(x):
            return x.reshape(x.size(0), x.size(1), heads, -1).transpose(1, 2)

        return (
            torch.nn.functional.scaled_dot_product_attention(
                split(q), split(k), split(v)
            )
            .transpose(1, 2)
            .reshape_as(q)
        )

    @staticmethod
    def symbolic(g, q, k, v, heads):
        return g.op(
            "com.microsoft::MultiHeadAttention", q, k, v, num_heads_i=heads
        ).setType(q.type())


class Rotary(torch.autograd.Function):
    @staticmethod
    def forward(ctx, t, pos, cos, sin, heads):
        x = t.reshape(t.shape[0], t.shape[1], heads, -1, 2)
        left, right = x[..., 0], x[..., 1]
        c, s = cos[: t.shape[1], None, :], sin[: t.shape[1], None, :]
        return torch.stack(
            (left * c - right * s, right * c + left * s), dim=-1
        ).flatten(2)

    @staticmethod
    def symbolic(g, t, pos, cos, sin, heads):
        return g.op(
            "com.microsoft::RotaryEmbedding",
            t,
            pos,
            cos,
            sin,
            num_heads_i=heads,
            interleaved_i=1,
        ).setType(t.type())


def attention(self, x):
    x = self.norm(x)
    q, k, v = self.to_qkv(x).chunk(3, dim=-1)
    phase = (
        torch.arange(1500, dtype=x.dtype)[:, None] * self.rotary_embed.freqs[None, :]
    )
    pos = torch.zeros((1,), dtype=torch.int64)

    def rotate(t):
        return Rotary.apply(t, pos, torch.cos(phase), torch.sin(phase), self.heads)

    out = Fused.apply(rotate(q), rotate(k), v, self.heads)
    if self.to_gates is not None:
        gate = self.to_gates(x).sigmoid().unsqueeze(-1)
        out = (out.reshape(x.shape[0], x.shape[1], self.heads, -1) * gate).flatten(2)
    return self.to_out(out)


def export(path):
    torch.manual_seed(40)
    ref = Audio2Beats("small0")
    model = ref.model.eval()
    probes = [torch.rand(1, t, 128) for t in (46, 132, 429, 812)]
    with torch.no_grad():
        expected = [model(x)["beat"].numpy() for x in probes]
        for mod in model.modules():
            if isinstance(mod, Attention):
                mod.forward = MethodType(attention, mod)
        torch.onnx.export(
            model,
            probes[1],
            path,
            opset_version=18,
            dynamo=False,
            input_names=["mel"],
            output_names=["beat", "downbeat"],
            dynamic_axes={name: {1: "frames"} for name in ["mel", "beat", "downbeat"]},
        )
    graph = onnx.load(path)
    mel = ref.spect.spect_class.mel_scale.fb.numpy().astype("<f4")
    onnx.helper.set_model_props(
        graph, {"openbeat_mel": base64.b64encode(mel.tobytes()).decode()}
    )
    onnx.checker.check_model(graph)
    onnx.save(graph, path)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])
    for x, target in zip(probes, expected):
        y = session.run(["beat"], {"mel": x.numpy()})[0]
        print(x.shape, np.max(np.abs(y - target)))
        np.testing.assert_allclose(y, target, atol=0.001, rtol=0.001)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    export(parser.parse_args().path)
