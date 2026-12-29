"""Create trusted sample dependency images and exercise offline tests both ways."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from akuma.lab.workspace import verify

JAVA_SOURCE = """import org.junit.Test;
import static org.junit.Assert.assertEquals;
import org.apache.commons.lang3.StringUtils;
public class AccountTest {
    @Test public void name(){assertEquals("Amal",StringUtils.trim(" Amal "));}
}
"""
MAVEN = """<project xmlns="http://maven.apache.org/POM/4.0.0">
<modelVersion>4.0.0</modelVersion><groupId>example</groupId><artifactId>test</artifactId><version>1</version>
<properties><maven.compiler.release>17</maven.compiler.release></properties>
<dependencies>
<dependency><groupId>junit</groupId><artifactId>junit</artifactId><version>4.13.2</version><scope>test</scope></dependency>
<dependency><groupId>org.apache.commons</groupId><artifactId>commons-lang3</artifactId><version>3.17.0</version></dependency>
</dependencies></project>"""
GRADLE = """plugins { id 'java' }
repositories { mavenCentral() }
dependencies {
    testImplementation 'junit:junit:4.13.2'
    implementation 'org.apache.commons:commons-lang3:3.17.0'
}
"""


def fixture(profile, source):
    if profile == "node":
        (source / "package.json").write_text(
            '{"private":true,"workspaces":["packages/*"]}'
        )
        pkg = source / "packages" / "names"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(
            '{"name":"names","version":"1.0.0","scripts":{"test":"node --test name.test.js"},"dependencies":{"lodash":"4.17.21"}}'
        )
        test = pkg / "name.test.js"
        test.write_text("""const test=require("node:test");
const assert=require("node:assert/strict");
test("name",()=>assert.equal(require("lodash").trim(" Amal "),"Amal"));""")
        return (
            test,
            """FROM node:22-bookworm
WORKDIR /opt/akuma
COPY . .
RUN npm install --ignore-scripts --no-fund --no-audit
""",
        )
    if profile == "python":
        test = source / "test_name.py"
        test.write_text(
            'from six import text_type\ndef test_name():assert text_type(" Amal ").strip()=="Amal"\n'
        )
        (source / "requirements.txt").write_text(
            "six==1.17.0 --hash=sha256:4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274\n"
        )
        return (
            test,
            """FROM python:3.12-slim
COPY requirements.txt /build/
RUN python -m pip install pytest==9.2.0 && python -m pip download --require-hashes --only-binary=:all: -r /build/requirements.txt -d /opt/akuma/wheels
""",
        )
    test = source / "src/test/java/AccountTest.java"
    test.parent.mkdir(parents=True)
    test.write_text(JAVA_SOURCE)
    if profile == "maven":
        (source / "pom.xml").write_text(MAVEN)
        return (
            test,
            """FROM maven:3.9.9-eclipse-temurin-17
WORKDIR /build
COPY . .
RUN mvn -B -q -Dmaven.repo.local=/opt/akuma/home/.m2/repository test
""",
        )
    (source / "build.gradle").write_text(GRADLE)
    return (
        test,
        """FROM gradle:8.12-jdk17
USER root
WORKDIR /build
COPY . .
RUN GRADLE_USER_HOME=/opt/akuma/home/.gradle gradle --no-daemon test && chmod -R a+rX /opt/akuma/home
""",
    )


def main(profile, root):
    source = root / "project"
    source.mkdir()
    test, recipe = fixture(profile, source)
    image = "akuma-" + profile + ":check"
    subprocess.run(
        ["docker", "build", "-f", "-", "-t", image, str(source)],
        input=recipe.encode(),
        check=True,
        timeout=360,
    )
    good = verify(source, profile, image)
    test.write_text(test.read_text().replace('"Amal"', '"Different"'))
    bad = verify(source, profile, image)
    print("DEPENDENCIES", profile, json.dumps([good, bad]), flush=True)
    assert good["verdict"] == "PASS" and bad["verdict"] == "FAIL"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(sys.argv[1], Path(tmp))
