#version 300 es
precision highp float;
precision highp int;

in vec3 pointPosition;
in vec3 pointColor;
in float pointAlpha;
out vec4 fragColor;

void main()
{
    fragColor = vec4(pointColor, pointAlpha);
}
